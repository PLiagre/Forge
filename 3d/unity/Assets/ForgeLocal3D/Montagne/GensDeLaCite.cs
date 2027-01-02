using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // La ville telle que ses habitants la trouvent : ce qui se dresse, les objets de la rue, les chantiers. Le relevé se fait d'un coup, sur
    // le fil d'affichage ; les places et les chemins s'en déduisent ailleurs, sans plus toucher au décor.
    public sealed class ReleveDeLaCite
    {
        public int version; // celle du décor qu'il décrit
        public SiteLu site; public KitCharge kit; public Func<float, float, float> sol;
        public readonly List<BatiPose> batis = new List<BatiPose>(); public readonly List<Detail> details = new List<Detail>(); public readonly List<Poste> etablis = new List<Poste>(); public readonly List<ChantierDresse> chantiers = new List<ChantierDresse>(); public readonly List<OuvrageDuSite> puits = new List<OuvrageDuSite>(); // ceux qu'on a creusés depuis 1400
        public readonly List<Sentiers.Pas[]> sentiers = new List<Sentiers.Pas[]>(); public readonly List<Scene> scenes = new List<Scene>();

        public LieuxDeLaCite Lieux() => new LieuxDeLaCite(site, kit, batis, details, etablis, chantiers.Select(c => OuvriersDeLaCite.Placer(c, kit, p => sol(p.x, p.y))), sol, puits, sentiers, scenes);
    }

    public sealed partial class CiteDeMontagne
    {
        public RuesDeLaCite Rues { get; private set; } // nul avant que la cité ne se dresse

        // Monte d'un cran quand quelque chose se dresse ou tombe, quand un chantier change d'étape, quand un de ses tas paraît ou s'épuise :
        // les places et les chemins ne sont plus les mêmes.
        public int Version { get; private set; }
        public bool Posee => Batie && accordee; // le décor ne bouge pas : il peut se relever
        // Le terrain tel qu'il est posé : une altitude au milieu de chaque maille, vers l'est puis vers le nord.
        public (float[] hauteurs, float2 coin, float largeur, int cote) Terrain => (releve.hauteurs, releve.coin, releve.largeur, ReliefDuSite.COTE);

        // L'étape d'un chantier et ses tas, tels qu'on les voit : vrai s'ils ont changé.
        static bool Bouge(Ouvert o)
        {
            int tas = 0; for (int k = 0; k < o.tas.Count; k++) if (o.tas[k].b.objet.activeSelf) tas |= 1 << k; var vu = (o.lu.Etape, tas); bool bouge = !vu.Equals(o.vu); o.vu = vu; return bouge;
        }

        // Le relevé de ce qui est debout. Les ponts n'y sont pas : le site les donne, et l'on passe dessus.
        public ReleveDeLaCite Relever()
        {
            if (!Posee) throw new InvalidOperationException("relever une cité qui bouge encore");
            var r = new ReleveDeLaCite { version = Version, site = Site, kit = ville.Kit, sol = Sol }; var communs = new HashSet<string>(Site.Communs.Select(c => c.Nom));
            foreach (var b in ville.Batiments)
            {
                if (b.maison == null || b.passager || b.objet == null || !b.objet.activeSelf) continue; string nom = b.objet.name; bool maison = b.ouvrage == ClientCite.MAISON, commun = b.ouvrage == null && communs.Contains(nom);
                if (b.ouvrage == null && !commun && nom.IndexOf("errasse", StringComparison.Ordinal) < 0) continue;
                var t = b.objet.transform; r.batis.Add(new BatiPose { maison = b.maison, ou = t.position, lacet = t.eulerAngles.y, etire = t.localScale.x, lot = maison ? b.lot : -1, nom = commun ? nom : null, porte = NomDeLaPorte(b) });
            }
            // L'ennemi devant ses murs, nul n'en sort, même par une porte brisée.
            if (Etat.Siege != null) foreach (var q in portes) if (q.Etat == EtatDePorte.Brisee && q.ouvrage == ClientCite.ENCEINTE) { var t = q.corps.objet.transform; r.batis.Add(new BatiPose { maison = Ouvrages.Vantaux(ville.Kit, q.graine, EtatDePorte.Close), ou = t.position, lacet = t.eulerAngles.y, etire = 1, lot = -1 }); }
            r.puits.AddRange(Creuses()); r.sentiers.AddRange(scenes.Sentiers.Traces); r.details.AddRange(Restent()); r.scenes.AddRange(Rangement.Scenes); r.etablis.AddRange(Rangement.Postes); foreach (var o in ouverts.Values) if (!o.acheve && o.places != null) r.chantiers.Add(Relever(o)); return r;
        }

        // Le nom d'une porte debout, telle que la ville la dit ; nul pour tout autre bâtiment.
        string NomDeLaPorte(Batiment b) { var q = portes.Find(x => x.corps == b); return q == null ? null : q.ouvrage == ClientCite.FORTERESSE ? "Porte du château" : q.nom; }

        ChantierDresse Relever(Ouvert o)
        {
            var d = new ChantierDresse { ouvrage = o.lu.Ouvrage, puits = o.SurUnLot && !o.Maison, etape = o.lu.Etape, lot = o.lu.Lot, identifiant = o.lu.Identifiant, debout = o.Maison && !o.tombe, amenagement = o.lu.Amenagement }; float2 Au(Batiment b) { var p = b.objet.transform.position; return new float2(p.x, p.z); }
            foreach (var a in o.aires) d.aires.Add(new Emprise { origine = a.coin, sens = a.sens, bornes = new float4(0, 0, a.largeur, a.fond) });
            if (o.Maison) { var l = Site.Lots[o.lu.Lot]; d.murs.Add(new Emprise { origine = P(l.A), sens = P(l.Vers), bornes = new float4(0, 0, l.Largeur, l.Profondeur) }); }
            else foreach (var b in o.murs) { var t = b.objet.transform; float k = t.localScale.x; foreach (var e in b.maison.pleins ?? new[] { b.maison.emprise }) d.murs.Add(Emprise.De(Au(b), t.eulerAngles.y, new float2(e.x * k, e.y), new float2(e.z * k, e.w))); } // d'une porte, ses deux côtés : on passe entre eux
            foreach (var (b, mur, bois) in o.echafaudages) d.Echafauder(b.maison, b.objet.transform.position, b.objet.transform.eulerAngles.y, mur, bois);
            foreach (var b in o.tas.Where(q => q.b.objet.activeSelf).Select(q => q.b).Concat(o.outils)) d.objets.Add((b.objet.name, Au(b), b.objet.transform.eulerAngles.y, b.objet.transform.localScale.x)); return d;
        }

        // Les bras que le monde paie sur chaque chantier, jusqu'où est montée l'étape en cours, et la matière qu'on y apporte.
        public IEnumerable<(string ouvrage, int lot, int bras, float part, string attend, double attendKg)> AuTravail()
        {
            foreach (var o in ouverts.Values) if (!o.acheve) { var (quoi, kg) = Attendu(o.lu); yield return (o.lu.Ouvrage, o.lu.Lot, (int)o.lu.Bras, o.Voulu(Array.IndexOf(ETAPES, o.lu.Etape)), quoi, kg); }
        }
        // La matière qu'un chantier fait venir en ce moment, et ce qu'il en manque encore ; nulle quand il monte ce qu'il a reçu, ou quand personne n'y travaille.
        public static (string quoi, double kg) Attendu(ChantierLu c) => c.Bras <= 0 || c.Arret != null ? (null, 0) : c.Travail == "bois" ? (c.Travail, c.BoisKg - c.BoisLivreKg) : c.Travail == "planches" ? (c.Travail, c.PlanchesKg - c.PlanchesLivreesKg) : c.Travail == "pierre" ? (c.Travail, c.PierreKg - c.PierreLivreeKg) : (null, 0);
    }
}
