using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // La cité et celui qui l'assiège : tant que le monde dit qu'une armée est sous ses murs, on voit son camp dans sa clairière, la terre qu'elle foule, ses machines et ses gens. Le même camp se
    // dresse dans la ville qu'on visite et dans l'assaut qu'on y livre ; il s'en va avec elle, et les bois y reviennent. Dans celle qu'on visite, des guetteurs veillent sur les murs qui tiennent.
    public sealed partial class CiteDeMontagne
    {
        static readonly float[] SEUILS_DU_CAMP = { 0.5f, 0.15f, 0.015f };                       // on voit ses tentes des murs, et de la montagne d'en face
        static readonly Color TOILE = new Color(0.82f, 0.74f, 0.60f); const float SOUCHES = 0.5f; // de la toile écrue ; la part des arbres coupés dont on voit encore la souche
        const float TOUR_D_UNE_MACHINE = 150, ENTRE_DEUX = 92.7f, PREMIERE_PIERRE = 40;         // dans la ville qu'on visite, on voit une machine tirer sans l'attendre le quart d'heure que ses servants y mettent

        public Assiegeant Assiegeant { get; set; }                                              // celui qu'une bataille y amène ; la cité qu'on visite tient le sien du monde
        public SiegeDevantLaCite Siege { get; private set; }                                    // nul tant que personne n'est devant ses murs
        public ChutesDeMur Chutes { get; private set; }                                         // dans la ville qu'on visite : ce que détache une pierre qui frappe, et le mur qui tombe ; une bataille a les siennes
        public GuetteursDeLaCite Guet { get; private set; }                                     // ceux de la garnison qui veillent ; nuls hors d'un siège, et dans une bataille
        PlanDuSiege camp; int camps; (string maison, int camp, int tentes, int machines, int enceinte) campe; (string maison, Color couleur) banniere, livree; string veille;
        readonly Dictionary<int2, Carreau> tentes = new Dictionary<int2, Carreau>(), bagages = new Dictionary<int2, Carreau>();

        // Accorde le camp à ce que le monde dit de l'assiégeant aujourd'hui.
        IEnumerator Assieger()
        {
            var a = EnArmes ? Assiegeant : Etat.Siege is SiegeDeLaCite s ? new Assiegeant { maison = s.Maison, camp = s.Camp, hommes = (int)s.Hommes, machines = s.Machines } : null; if (EtapeDeLEnceinte == 0) a = null; int combien = a == null ? 0 : PlanDuSiege.TentesPour(a.hommes);
            if (a != null && campe.maison == a.maison && campe.camp == a.camp) combien = math.max(combien, campe.tentes); // une armée qui fond ne démonte pas ses tentes
            for (var f = Rentrer(); f.MoveNext();) yield return null;
            var voulu = a == null ? default : (a.maison ?? "", a.camp, combien, a.machines, EtapeDeLEnceinte); if (voulu.Equals(campe)) { Battre(); Veiller(); yield break; } campe = voulu; var ancien = camp; PlanDuSiege neuf = null;
            if (a != null)
            {
                if (!EnArmes)
                {
                    if (banniere.maison != a.maison) { var lue = LireLaCouleur(a.maison, port); while (!lue.IsCompleted) yield return null; banniere = (a.maison, lue.Result); } a.couleur = banniere.couleur;
                    if (Etat.Maitre != null && livree.maison != Etat.Maitre) { var lue = LireLaCouleur(Etat.Maitre, port); while (!lue.IsCompleted) yield return null; livree = (Etat.Maitre, lue.Result); }
                }
                var enceinte = Site.Enceintes[EtapeDeLEnceinte - 1]; var calcul = Task.Run(() => new PlanDuSiege(Site, enceinte, Sol, a.camp, combien, a.machines)); while (!calcul.IsCompleted) yield return null; if (calcul.IsFaulted) throw calcul.Exception.GetBaseException(); neuf = calcul.Result;
            }
            camp = neuf; camps++; entassees = -1;

            // La terre d'abord, puis les arbres, puis ce qu'on y pose.
            float2 bas = float.MaxValue, haut = float.MinValue; foreach (var p in new[] { ancien, neuf }) if (p != null) { bas = math.min(bas, p.Bas); haut = math.max(haut, p.Haut); }
            if (math.all(bas < haut)) { var q = ReliefDuSite.Zone(releve, bas - 4, haut + 4); ReliefDuSite.Retoucher(ref releve, Site, Batis(), Travailles(), q); ville.Sol.Retoucher(releve, q); if (Batie) yield return null; } Defricher(); if (Rangement != null) Entasser(ville.Ambiance.Actuelle.meules);
            var souches = neuf == null ? null : ville.Foret.Abattus(neuf.Bas, neuf.Haut); var matieres = ville.Kit.Matieres; Color32 drap = a?.couleur ?? Color.white;
            var composes = Task.Run(() =>
            {
                var t = new Dictionary<int2, Carreau>(); var b = new Dictionary<int2, Carreau>(); if (neuf == null) return (t, b);
                foreach (var d in neuf.Tentes) Joncher(t, d, 51, teintes => { teintes[matieres.Indice("couleurs")] = drap; teintes[matieres.Indice("toile")] = TOILE * (0.9f + 0.14f * math.frac(d.ou.x * 0.37f + d.ou.z * 0.61f)); }); foreach (var d in neuf.Objets) Joncher(b, d, 53);
                foreach (var (ou, hauteur, tirage) in souches) if (tirage * 13 % 1 < SOUCHES && neuf.Tombe(ou.xz, tirage) && neuf.Nu(ou.xz)) Joncher(b, new Detail { piece = tirage * 37 % 1 < 0.7f ? "chicot_0" : "chicot_1", ou = ou, cap = tirage * 7777, taille = math.clamp(hauteur / 17, 0.45f, 1.15f) }, 53);
                foreach (var c in t.Values.Concat(b.Values)) c.Signer(); return (t, b);
            });
            while (!composes.IsCompleted) yield return null; if (composes.IsFaulted) throw composes.Exception.GetBaseException();
            Batiment AuCamp(MaisonComposee m, Vector3 ou, string nom) { var b = ville.Semer(m, ou, nom, CARREAU_DU_SEMIS, SEUILS_DU_CAMP); b.passager = true; return b; }
            for (var f = Rejoindre(tentes, composes.Result.t, CARREAU_DU_SEMIS, 1, 4, "Tentes ", AuCamp); f.MoveNext();) yield return null; for (var f = Rejoindre(bagages, composes.Result.b, CARREAU_DU_SEMIS, 1, 2, "Camp ", AuCamp); f.MoveNext();) yield return null;

            if (neuf == null) { if (Siege != null) Destroy(Siege.gameObject); Siege = null; Veiller(); yield break; }
            if (!EnArmes && Chutes == null) { var poussiere = Enfant("Poussière").AddComponent<Poussiere>(); poussiere.Preparer(ville.reglages.shaderPoussiere); Chutes = Enfant("Chutes").AddComponent<ChutesDeMur>(); Chutes.Preparer(ville.reglages.shaderFracas, ville, Sol, poussiere); }
            if (Siege == null) { Siege = Enfant("Siège").AddComponent<SiegeDevantLaCite>(); Siege.Menee = EnArmes; if (!EnArmes) { Siege.Cadence = new Cadence { premiere = PREMIERE_PIERRE, tour = TOUR_D_UNE_MACHINE, ecart = ENTRE_DEUX }; Siege.Coup = (ou, vers) => Chutes.Frapper(ou, vers, false, 0.85f); Siege.Depart = Chutes.Lancer; } }
            Siege.Dresser(ville, neuf, a.couleur); Battre(); Veiller();
            Debug.Log("SIÈGE : " + neuf.NombreDeTentes + " tentes, " + neuf.Engins.Count + " machines, " + neuf.Gens.Count + " personnes et " + neuf.Feux.Count + " feux devant le pan " + a.camp + ", autour de " + neuf.Camp + ", machines en " + string.Join(" ", neuf.Engins.Select(e => e.ou.xz)) + ", " + tentes.Count + " et " + bagages.Count + " carreaux");
        }

        // Dans la ville qu'on visite, les machines battent le pan que le monde dit, ou rien ; dans un assaut, le film de la bataille les commande.
        void Battre()
        {
            if (Siege == null || EnArmes) return; var p = Etat.Siege.Battu >= 0 ? PanDeVille(Etat.Siege.Battu) : null; Chutes.Guetter(p);
            for (int k = 0; k < Siege.Machines; k++) if (p != null && !p.Perce) Siege.Viser(k, new float3(p.Milieu.x, Sol(p.Milieu), p.Milieu.y), p.Sens); else Siege.Taire(k);
        }

        // Poste la garnison sur les murs qui tiennent, tant que l'ennemi est devant : elle quitte le pan qu'il bat et celui qui tombe.
        void Veiller()
        {
            if (EnArmes) return; if (Siege == null) { if (Guet != null) Destroy(Guet.gameObject); Guet = null; veille = null; return; }
            var s = Etat.Siege; string voulue = s.Garnison / GuetteursDeLaCite.PAR_GUETTEUR + " " + s.Battu + " " + camps + " " + livree.maison + " " + string.Join(",", pans.Where(p => p.Perce).Select(p => p.rang)); if (voulue == veille) return; veille = voulue;
            if (Guet == null) Guet = Enfant("Guetteurs").AddComponent<GuetteursDeLaCite>(); Guet.Garnir(ville, GuetteursDeLaCite.Poster(pans, s.Garnison, s.Battu, camp.Camp), livree.maison != null ? livree.couleur : banniere.couleur);
        }

        // Pose un objet dans son carreau. `teindre` : ce qui change des teintes ordinaires.
        void Joncher(Dictionary<int2, Carreau> carreaux, Detail d, uint sel, System.Action<Color32[]> teindre = null)
        {
            var c = (int2)math.floor(d.ou.xz / CARREAU_DU_SEMIS);
            if (!carreaux.TryGetValue(c, out var f))
            {
                carreaux[c] = f = new Carreau { origine = new float3((c.x + 0.5f) * CARREAU_DU_SEMIS, d.ou.y, (c.y + 0.5f) * CARREAU_DU_SEMIS), c = new Ouvrages.Composeur(ville.Kit, Graine(c.x * 131 + c.y, sel), 2) }; var teintes = CompositionDeMaison.TeinterUnObjet(ville.Kit.Matieres, Graine(c.x * 131 + c.y, sel + 1)); teindre?.Invoke(teintes); f.c.m.teintes = teintes;
            }
            f.c.Poser(d.piece, d.ou - f.origine, math.radians(d.cap), d.taille > 0 ? d.taille : 1, d.ou.xz * 0.37f, 0, d.mural, d.pente);
        }

        // La couleur d'une maison est celle de la livrée de son pays, sur la carte comme au camp.
        static Task<Color> LireLaCouleur(string maison, int port) => Task.Run(() =>
        {
            using (var guerre = new ClientGuerre(port, DELAI)) using (var armes = new ClientArmes(port, DELAI)) { var terres = guerre.LireTerres(); var lues = armes.Lire(); string pays = CarteDeLaGuerre.PaysDeLaMaison(terres.Donnees, maison); return Blasons.Livree(lues.Donnees, pays, CabinetDeCarte.Couleurs?.Couleur(pays) ?? CouleursDesPays.Repli(pays)); }
        });
    }
}
