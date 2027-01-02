using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Un bâtiment tel qu'il est posé : ce que les passants contournent, et ce qu'ils y trouvent. `lot` : celui d'une maison, −1 sinon ;
    // `nom` : celui d'un bâtiment commun, nul sinon ; `porte` : celui d'une porte de ville ou de château, nul sinon.
    public struct BatiPose { public MaisonComposee maison; public float3 ou; public float lacet, etire; public int lot; public string nom, porte; }

    // La porte d'une maison : le chemin du dedans au pied de ses marches, et le premier pas dehors.
    public sealed class Seuil { public float2 pied; public float3[] sortie, entree; }

    // Un endroit où l'on se tient : d'où l'on y vient, où l'on s'arrête, vers où l'on regarde. `dedans` : on y entre, et la rue ne nous voit
    // plus. `lot` : celui de sa maison, ou le rang de son groupe quand plusieurs places vont ensemble.
    public sealed class Halte
    {
        public string sorte, nom; public float2 abord; public float3 ou; public float cap; public bool dedans; public int lot = -1;
        public float3[] entree;       // les pas hors de la grille, de l'abord à la place ; nul s'il n'y en a pas
        public bool echelle;          // on y monte par une échelle, du pied de laquelle `abord` est la place
        public string geste, charge;  // ce qu'on y fait, quand la place le dit
        public float du, au = 2;      // entre quelles parts de l'étape en cours on y travaille
        public Chemin ronde;          // le tour que court un enfant depuis cette place, et qui l'y ramène
    }

    // Un chantier où l'on travaille : les bras que le monde y paie, le sol qu'ils foulent, ce qui s'y dresse, leurs places et leurs tas.
    public sealed class ChantierVu
    {
        public string ouvrage, etape; public int lot, bras; public long identifiant = -1; public float part; // où en est l'étape, de 0 à 1
        public bool debout, amenagement; // la maison qu'on y change est encore debout ; on n'en refait que le dedans
        public string attend; public double attendKg; // la matière que le monde doit encore y livrer, et combien ; nulle s'il a tout reçu
        public readonly List<Emprise> aires = new List<Emprise>(), barres = new List<Emprise>(); public readonly List<Halte> postes = new List<Halte>(), tas = new List<Halte>();
        public readonly List<Halte> libres = new List<Halte>(); // par terre, où se tiennent ceux qui n'ont pas trouvé de place à l'ouvrage
    }

    // Où vont les gens : les portes des maisons, les puits, les étals, la halle, l'église, le four, le moulin, les bancs, les champs et les
    // routes, tels que le décor les montre. Rien n'y est tiré du monde : ce sont des places, pas des personnes. Tout ce qui se lit ici se
    // calcule hors du fil d'affichage.
    public sealed partial class LieuxDeLaCite
    {
        public const float BOUT_DU_MONDE = 600; // au-delà, une route sort de la vue : on n'y suit plus personne

        public readonly VoiesDeLaCite Voies;
        public readonly Dictionary<int, Seuil> Seuils = new Dictionary<int, Seuil>(); public readonly Dictionary<int, Halte> Portes = new Dictionary<int, Halte>(); // par lot : d'où l'on sort de chez soi ; la même porte, pour qui vient d'ailleurs
        public readonly Dictionary<int, Halte> Comptoirs = new Dictionary<int, Halte>(), Devantures = new Dictionary<int, Halte>(), Etablis = new Dictionary<int, Halte>(); // par lot : derrière l'étal d'une échoppe ; devant lui, le chaland ; à l'ouvrage devant un atelier
        public readonly List<Halte> Puits = new List<Halte>(), Etals = new List<Halte>(), Chalands = new List<Halte>(), Halle = new List<Halte>(), Eglises = new List<Halte>(), Sorties = new List<Halte>(), Champs = new List<Halte>(), Bancs = new List<Halte>(), Causettes = new List<Halte>(), Jeux = new List<Halte>(), Aumones = new List<Halte>(), Guets = new List<Halte>();
        public readonly Dictionary<string, List<Halte>> Communs = new Dictionary<string, List<Halte>>(); // par nom : où l'on travaille au moulin, au four, au grenier
        public readonly List<ChantierVu> Chantiers = new List<ChantierVu>();

        readonly SiteLu site; readonly List<PontDuSite> ponts; readonly List<(Emprise ou, float haut)> tabliers; readonly Func<float, float, float> terrain; readonly List<Emprise> murs = new List<Emprise>(); readonly Carreaux pres; readonly List<Sentiers.Pas[]> traces;

        // Le cap d'un passant qui regarde vers `d` : 0 vers le nord, en radians.
        public static float Cap(float2 d) => math.atan2(d.x, d.y);
        static float2 P(Vector2 v) => new float2(v.x, v.y);
        static float2 P(Vector3 v) => new float2(v.x, v.y);
        static uint Graine(int rang, uint sel) => math.max(1u, math.hash(new uint2((uint)rang + 1, sel)));

        // Un repère posé : x le long de la façade, z vers le fond.
        struct Repere
        {
            public float2 o, x, z; public float y;
            public Repere(float3 ou, float lacet) { math.sincos(math.radians(lacet), out float s, out float c); o = ou.xz; y = ou.y; x = new float2(c, -s); z = new float2(s, c); }
            public float2 Ou(float a, float b) => o + x * a + z * b;
        }

        // Les ponts où l'on passe : ceux de la rivière, puis celui du château.
        public static IEnumerable<PontDuSite> Ponts(SiteLu s) => s.Ponts.Concat(s.Ouvrages.Where(o => o.Sorte == "pont").Select(o => new PontDuSite { Nom = "Pont du château", Milieu = new Vector3(o.Milieu.x, o.Milieu.y, s.NiveauDeLaForteresse), Cap = o.Cap, Arches = o.Arches }));

        // La hauteur où se posent les pieds : le tablier d'un pont, les marches d'un escalier de berge, le terrain ailleurs.
        readonly List<Descente> descentes = new List<Descente>();
        public float Altitude(float2 p)
        {
            float h = terrain(p.x, p.y); foreach (var (ou, haut) in tabliers) if (math.all(math.abs(ou.Vers(p)) < ou.bornes.zw)) h = math.max(h, haut);
            foreach (var e in descentes) if (e.Porte(p, out float marche)) h = math.max(h, marche);
            return h;
        }

        // `batis` : tout ce qui se dresse. `details` : les objets de la rue. `etablis` : les places des artisans devant leur porte. `puits` :
        // ceux qu'on a creusés depuis que le site est levé ; on y va comme aux autres. `sentiers` : les traces qui mènent aux rues. `scenes` :
        // ce que la ville a fait de ses terrains vides, où l'on jardine, où l'on étend son linge.
        public LieuxDeLaCite(SiteLu site, KitCharge kit, IEnumerable<BatiPose> batis, IEnumerable<Detail> details, IEnumerable<Poste> etablis, IEnumerable<ChantierVu> chantiers, Func<float, float, float> terrain, IEnumerable<OuvrageDuSite> puits = null, IEnumerable<Sentiers.Pas[]> sentiers = null, IEnumerable<Scene> scenes = null)
        {
            var communs = puits == null ? site.Communs : site.Communs.Concat(puits).ToList();
            this.site = site; this.terrain = terrain; ponts = Ponts(site).ToList(); tabliers = ponts.Select(p => { var demi = new float2(p.Arches * Ouvrages.ARCHE / 2, 2.4f); return (Emprise.De(new float2(p.Milieu.x, p.Milieu.y), p.Cap, -demi, demi), p.Milieu.z); }).ToList(); var poses = batis.ToList(); var objets = details.Where(d => !d.mural).ToList(); Chantiers.AddRange(chantiers);
            foreach (var b in poses) if (b.maison != null) murs.AddRange(VoiesDeLaCite.Arrets(kit, b.maison, b.ou.xz, b.lacet, b.etire));
            var dresses = Chantiers.Count > 0 ? new Carreaux(murs, FROLE) : null; // ce qui est debout avant les chantiers
            foreach (var d in objets) { var p = kit.Piece(kit.Rang(d.piece)); murs.Add(d.piece == "lavoir" ? Emprise.De(d.ou.xz, d.cap, -SOUS_LE_LAVOIR, SOUS_LE_LAVOIR) : Emprise.De(d.ou.xz, d.cap, new float2(p.bas.x, p.bas.z), new float2(p.haut.x, p.haut.z))); }
            foreach (var c in communs) if (CiteDeMontagne.OBJETS.Contains(c.Sorte)) { var p = kit.Piece(kit.Rang(c.Sorte)); murs.Add(Emprise.De(P(c.Milieu), c.Cap, new float2(p.bas.x, p.bas.z), new float2(p.haut.x, p.haut.z))); }
            foreach (var e in etablis) murs.Add(new Emprise { origine = e.ou, sens = new float2(1, 0), bornes = new float4(-0.2f, -0.2f, 0.2f, 0.2f) }); // on contourne aussi celui qui y travaille
            foreach (var c in Chantiers) murs.AddRange(c.barres);
            foreach (var s in scenes ?? Enumerable.Empty<Scene>()) if (s.descente is Descente e) { descentes.Add(e); murs.AddRange(e.Joues()); }
            var cours = Choisir(scenes); foreach (var s in cours) foreach (var a in s.arbres) murs.Add(new Emprise { origine = a.ou, sens = new float2(1, 0), bornes = new float4(-0.2f, -0.2f, 0.2f, 0.2f) });
            pres = new Carreaux(murs, FROLE); traces = sentiers == null ? new List<Sentiers.Pas[]>() : sentiers.ToList();

            var portes = new List<(float2 seuil, float2 dehors)>(); var parvis = new List<Emprise>(); var sentes = LesChamps(); foreach (var t in traces) for (int i = 0; i + 1 < t.Length; i++) sentes.Add((t[i].ou, t[i + 1].ou));
            foreach (var c in Chantiers) foreach (var a in c.aires) { parvis.Add(a); Desservir(a, sentes); }
            foreach (var s in cours.Concat((scenes ?? Enumerable.Empty<Scene>()).Where(s => s.sorte == ScenesDeLaCite.TOURNANT))) parvis.Add(Ouverte(s)); foreach (var d in objets.Where(EstUnCamp)) { parvis.Add(LAire(d)); Desservir(LAire(d), sentes); } foreach (var e in descentes) sentes.Add((e.haut - e.vers * Descente.PALIER, e.haut + e.vers * (e.Longueur + 0.6f)));
            // De part et d'autre d'une porte, de quoi se tenir à côté de la voie.
            foreach (var b in poses) if (b.porte != null) foreach (var (de, a) in new[] { (-AU_GUET, 0f), (Ouvrages.PORTE_PROFONDE, Ouvrages.PORTE_PROFONDE + AU_GUET) }) parvis.Add(Emprise.De(b.ou.xz, b.lacet, new float2(0, de), new float2(Ouvrages.PORTE_LARGE, a)));
            foreach (var b in poses)
            {
                // Devant un bâtiment commun, un parvis, et de quoi y venir de la rue la plus proche : le four et le grenier n'ont pas de porte.
                if (b.maison != null && b.nom != null)
                {
                    var e = b.maison.emprise; var c = site.Communs.Find(o => o.Nom == b.nom); if (c == null || c.Sorte == "clocher" || c.Sorte == "halle") continue; var ici = new Repere(b.ou, b.lacet);
                    parvis.Add(Emprise.De(b.ou.xz, b.lacet, new float2(e.x - 0.8f, e.y - 3.6f), new float2(e.z + 0.8f, e.y))); 
                    foreach (float part in new[] { 0.5f, 0.2f, 0.8f, 0f, 1f }) { float2 devant = ici.Ou(math.lerp(e.x, e.z, part), e.y - 1.6f); if (Rejoindre(devant, 45, out var rue)) { sentes.Add((devant, rue)); break; } } // une charrette peut barrer le milieu
                }
                if (b.maison == null || b.maison.porte.Equals(default(float3)) || b.lot < 0 && b.nom == null) continue; var r = new Repere(b.ou, b.lacet); float x = b.maison.porte.x; int marches = 0;
                foreach (var p in b.maison.poses) { string nom = kit.Piece(p.piece).nom; if (nom.StartsWith("perron_", StringComparison.Ordinal)) marches = int.Parse(nom.Substring(7)); }
                float bord = marches > 0 ? -VoiesDeLaCite.PROFONDEUR_DU_SEUIL : 0, bas = bord - VoiesDeLaCite.MARCHE * marches - 0.3f; float2 pied = r.Ou(x, bas), dedans = r.Ou(x, 0.35f), palier = r.Ou(x, bord);
                var sortie = new[] { new float3(dedans.x, r.y, dedans.y), new float3(palier.x, r.y, palier.y) }; var s = new Seuil { pied = pied, sortie = sortie, entree = sortie.Reverse().ToArray() }; portes.Add((r.Ou(x, -0.05f), -r.z));
                if (b.lot >= 0) { Seuils[b.lot] = s; Portes[b.lot] = new Halte { sorte = "porte", abord = pied, ou = sortie[0], cap = Cap(r.z), dedans = true, entree = s.entree, lot = b.lot }; }
                else if (b.nom.StartsWith("Saint", StringComparison.Ordinal)) Eglises.Add(new Halte { sorte = "église", nom = b.nom, abord = pied, ou = sortie[0], cap = Cap(r.z), dedans = true, entree = s.entree });
                else Commun(b.nom).Add(new Halte { sorte = "porte", nom = b.nom, abord = pied, ou = sortie[0], cap = Cap(r.z), dedans = true, entree = s.entree });
            }
            // On ne va dans la cour du château que pour y bâtir ; on y contourne alors ce qui monte, une grue ou un donjon.
            Voies = new VoiesDeLaCite(site, murs, portes, Altitude, parvis, sentes, Chantiers.Any(c => c.ouvrage == ClientCite.FORTERESSE) ? site.Cour.Select(P).ToArray() : null);

            foreach (var b in poses)
            {
                if (b.maison == null || b.lot < 0) continue; var r = new Repere(b.ou, b.lacet);
                foreach (var p in b.maison.poses)
                {
                    string nom = kit.Piece(p.piece).nom; if (p.ou.y > 0.5f || p.ou.z > 0.5f || !nom.StartsWith("rdc_", StringComparison.Ordinal) || !nom.EndsWith("_echoppe", StringComparison.Ordinal)) continue;
                    float2 c = r.Ou(p.ou.x + KitDeMontagne.TRAVEE, 0.5f), devant = r.Ou(p.ou.x + KitDeMontagne.TRAVEE, -1.05f); Comptoirs[b.lot] = new Halte { sorte = "comptoir", ou = new float3(c.x, r.y, c.y), abord = devant, cap = Cap(-r.z), lot = b.lot };
                    if (Voies.Approcher(devant, 0.6f, out devant)) Devantures[b.lot] = new Halte { sorte = "devanture", abord = devant, ou = Au(devant), cap = Cap(r.z), lot = b.lot };
                }
            }
            foreach (var e in etablis) if (Voies.Approcher(e.ou, 1.9f, out var abord)) Etablis[e.lot] = new Halte { sorte = "établi", abord = abord, ou = Au(e.ou), cap = e.cap, lot = e.lot, entree = new[] { Au(e.ou) } };
            foreach (var c in communs) LeCommun(c, kit, poses.FirstOrDefault(b => b.nom == c.Nom));
            foreach (var d in objets) LObjet(d, kit);
            foreach (var b in poses) if (b.porte != null) LaPorte(b);
            LesRoutes(); SurLaPlace(); DansLesRues(); foreach (var s in cours) { LaCour(s, kit); Gambader(s); }
            foreach (var l in new[] { Puits, Lavoirs, Etals, Etalages, Chalands, Halle, Eglises, Sorties, Champs, Bancs, Causettes, Jeux, Aumones, Guets, Planches, Public, Besognes }.Concat(Communs.Values)) l.RemoveAll(h => !Joindre(h, 1.2f));
            foreach (var c in Chantiers) if (c.debout && Portes.TryGetValue(c.lot, out var porte)) AutourDeLaMaison(c, porte);
            foreach (var c in Chantiers)
            {
                // Un plancher neuf s'arrête au vieux mur qu'il rejoint.
                c.postes.RemoveAll(h => !Joindre(h, h.echelle || h.dedans ? 2.5f : 1.6f) || !h.echelle && !h.dedans && Barre(h) || h.echelle && dresses.Touche(h.ou.xz, 0.1f));
                c.tas.RemoveAll(h => !Joindre(h, 1.6f) || Barre(h)); AuSol(c);
            }
            Bancs.RemoveAll(b => Chantiers.Any(c => c.postes.Concat(c.tas).Any(h => !h.dedans && math.distance(h.ou.xz, b.ou.xz) < 0.6f))); // on ne s'assied pas là où un ouvrier travaille
        }

        // Rattache une place à la grille : là d'où l'on y vient, et le dernier pas s'il en reste un à faire. Faux si rien n'y mène.
        bool Joindre(Halte h, float rayon)
        {
            if (!Voies.Approcher(h.abord, rayon, out h.abord)) return false; if (h.entree == null && !h.dedans && !h.echelle && math.distance(h.abord, h.ou.xz) > 0.05f) h.entree = new[] { h.ou }; return true;
        }

        // Une maison encore debout : ceux qui l'habitent gardent leur porte, et ceux qui en refont le dedans y entrent.
        const float DEVANT_LA_PORTE = 1.1f; const int DEDANS = 8;
        static void AutourDeLaMaison(ChantierVu c, Halte porte)
        {
            foreach (var l in new[] { c.postes, c.tas, c.libres }) l.RemoveAll(h => math.distance(h.ou.xz, porte.abord) < DEVANT_LA_PORTE); if (!c.amenagement) return;
            for (int k = 0; k < DEDANS; k++) c.postes.Add(new Halte { sorte = "dedans", abord = porte.abord, ou = porte.ou, cap = porte.cap, dedans = true, entree = porte.entree, lot = c.lot });
        }

        // Par terre, on ne retient que les places où l'on va : un échafaudage ferme la maison qu'il entoure. Elles passent avant celles du
        // dedans, et chacune coûte un champ de chemins.
        void AuSol(ChantierVu c)
        {
            var la = c.libres.Where(h => Joindre(h, 1.6f) && !Barre(h)).Take(c.ouvrage == ClientCite.MAISON ? 12 : 40).ToList(); int dedans = c.postes.FindIndex(h => h.dedans); c.postes.InsertRange(dedans < 0 ? c.postes.Count : dedans, la);
        }

        // Vrai si quelque chose se dresse à cette place, ou entre elle et la grille.
        bool Barre(Halte h) { for (int k = 0; k <= 6; k++) if (pres.Touche(math.lerp(h.ou.xz, h.abord, k / 6f), 0.16f)) return true; return false; }

        List<Halte> Commun(string nom) { if (!Communs.TryGetValue(nom, out var l)) Communs[nom] = l = new List<Halte>(); return l; }
        float3 Au(float2 p) => new float3(p.x, Altitude(p), p.y);
        // Une place sur la grille, tournée vers un point ; nulle si l'on n'y tient pas.
        Halte Tenir(string sorte, string nom, float2 ou, float2 vers) => Voies.Libre(ou) ? new Halte { sorte = sorte, nom = nom, abord = ou, ou = Au(ou), cap = Cap(vers - ou) } : null;
        static void Mettre(List<Halte> l, Halte h) { if (h != null) l.Add(h); }

        void LeCommun(OuvrageDuSite c, KitCharge kit, BatiPose bati)
        {
            float2 o = P(c.Milieu); var r = new Repere(bati.maison != null ? bati.ou : new float3(o.x, 0, o.y), c.Cap);
            switch (c.Sorte)
            {
                case "puits": case "fontaine":
                {
                    var p = kit.Piece(kit.Rang(c.Sorte)); float2 demi = new float2(math.max(-p.bas.x, p.haut.x), math.max(-p.bas.z, p.haut.z)); var m = new Repere(new float3(o.x, 0, o.y), c.Cap);
                    for (int k = 0; k < 8; k++) { float a = k * math.PI / 4; math.sincos(a, out float s, out float co); float2 q = new float2(s, co) * (demi + 0.42f) / math.max(math.abs(s), math.abs(co)) * (k % 2 == 1 ? 0.86f : 1); Mettre(Puits, Tenir("puits", c.Nom, m.Ou(q.x, q.y), o)); }
                    break;
                }
                case "halle":
                    if (bati.maison == null) break; // des allées entre les poteaux, là où l'on pèse et où l'on dépose
                    for (int k = 0; k < c.Fermes; k++) foreach (float x in new[] { 3.75f, 5.25f }) Mettre(Halle, Tenir("halle", c.Nom, r.Ou(x, k * 3 + 1.5f), r.Ou(x < 4.5f ? 0 : 9, k * 3 + 1.5f)));
                    break;
                case "four":
                    if (bati.maison == null) break; var fournil = Commun(c.Nom); Mettre(fournil, Tenir("fournée", c.Nom, r.Ou(-0.22f, -1.35f), r.Ou(-0.22f, 0))); // la bouche regarde vers −z ; la pelle passe à sa droite
                    foreach (var q in new[] { new float2(1.5f, -1.9f), new float2(-1.3f, -2.1f), new float2(0.4f, -2.8f) }) Mettre(fournil, Tenir("attente", c.Nom, r.Ou(q.x, q.y), r.Ou(0, -0.6f)));
                    break;
                case "grenier": if (bati.maison != null) foreach (float x in new[] { -0.6f, 0.6f }) Mettre(Commun(c.Nom), Tenir("réserve", c.Nom, r.Ou(x, -2.4f), r.Ou(x, 0))); break;
                case "eglise":
                    if (bati.maison == null) break; // de part et d'autre du portail, ceux qui demandent l'aumône
                    foreach (float x in new[] { 1.6f, 5.9f, 0.5f, 7.0f }) Mettre(Aumones, Tenir("aumône", c.Nom, r.Ou(x, -0.75f), r.Ou(x, -4)));
                    break;
            }
        }

        int etals; // le rang de l'étal où l'on en est : ses chalands portent le même
        void LObjet(Detail d, KitCharge kit)
        {
            var r = new Repere(d.ou, d.cap);
            if (d.piece.StartsWith("etal_a_terre_", StringComparison.Ordinal)) Vendre(Etalages, "étalage", d, r, 0.98f, -1.15f, 0.45f);
            else if (d.piece == "table_de_changeur") Vendre(Etals, "change", d, r, 0.8f, -0.86f, 0.34f);
            else if (d.piece == "treteaux") LesTreteaux(d, r);
            else if (d.piece == "lavoir") LeLavoir(d, r);
            else if (EstUnCamp(d)) LeCamp(d);
            else if (d.piece.StartsWith("etal_", StringComparison.Ordinal))
            {
                // Le marchand se tient entre sa table et le fond de sa toile ; il y entre par le côté libre. Ses chalands lui font face.
                foreach (float cote in new[] { 1.85f, -1.85f })
                {
                    float2 abord = r.Ou(cote, 0.95f), place = r.Ou(0.1f * cote, 0.86f); if (!Voies.Libre(abord)) continue;
                    Etals.Add(new Halte { sorte = "étal", nom = d.piece, abord = abord, ou = Au(place), cap = Cap(-r.z), entree = new[] { Au(place) }, lot = etals }); break;
                }
                foreach (float x in new[] { -0.75f, 0.1f, 0.85f }) { var h = Tenir("chaland", d.piece, r.Ou(x, -1.42f), r.Ou(x, 0)); if (h != null) { h.lot = etals; Chalands.Add(h); } }
                etals++;
            }
            else if (d.piece == "banc" || d.piece == "banc_de_pierre") { float2 abord = r.Ou(0, -0.8f); foreach (float x in new[] { -0.36f, 0.36f }) Bancs.Add(new Halte { sorte = "banc", abord = r.Ou(x, -0.8f), ou = new float3(r.Ou(x, -0.02f).x, d.ou.y, r.Ou(x, -0.02f).y), cap = Cap(-r.z), entree = new[] { new float3(r.Ou(x, -0.02f).x, d.ou.y, r.Ou(x, -0.02f).y) } }); }
        }

        // Aux deux bouts d'un passage, contre un piédroit et hors de la voie des charrettes : l'un surveille la route, l'autre voit qui entre en ville.
        const float AU_GUET = 2;
        void LaPorte(BatiPose b)
        {
            const float PIEDROIT = 0.75f, DEVANT = 0.9f; var r = new Repere(b.ou, b.lacet); const float GAUCHE = PIEDROIT, DROITE = Ouvrages.PORTE_LARGE - PIEDROIT;
            void Veiller(float z, float vers, params float[] cotes) { foreach (float x in cotes) { var h = Tenir("guet", b.porte, r.Ou(x, z), r.Ou(x, z + vers)); if (h == null) continue; Guets.Add(h); return; } }
            Veiller(-DEVANT, -1, GAUCHE, DROITE); Veiller(Ouvrages.PORTE_PROFONDE + DEVANT, 1, DROITE, GAUCHE);
        }

        // Une route s'en va : le dernier point d'où l'on nous voit encore.
        void LesRoutes()
        {
            foreach (var r in site.Rues)
            {
                if (r.Sorte != "chemin") continue; int k = r.Axe.Length - 1; while (k > 0 && math.length(P(r.Axe[k])) > BOUT_DU_MONDE) k--; if (k < 2 || k == r.Axe.Length - 1 && math.length(P(r.Axe[k])) < BOUT_DU_MONDE * 0.6f) continue;
                float2 p = P(r.Axe[k]); Sorties.Add(new Halte { sorte = "route", nom = r.Nom, abord = p, ou = Au(p), cap = Cap(p - P(r.Axe[k - 1])), dedans = true });
            }
        }

        // Les bords de champ qu'un chemin touche : de là, une sente mène à quelques pas dans les sillons.
        List<(float2 a, float2 b)> LesChamps()
        {
            var sentes = new List<(float2, float2)>(); var bords = new List<float2>();
            foreach (var r in site.Rues) if (r.Sorte == "chemin" || r.Quartier == "village") for (int i = 0; i + 1 < r.Axe.Length; i++) { float2 a = P(r.Axe[i]), b = P(r.Axe[i + 1]); int n = (int)math.ceil(math.distance(a, b) / 6); for (int k = 0; k < n; k++) bords.Add(math.lerp(a, b, k / (float)n)); }
            for (int c = 0; c < site.Champs.Count; c++)
            {
                var q = site.Champs[c].Contour.Select(P).ToArray(); float2 milieu = q.Aggregate(default(float2), (s, p) => s + p) / q.Length; var vus = new List<(float d, float2 de, float2 au)>();
                foreach (var p in bords)
                {
                    if (math.length(p) > BOUT_DU_MONDE) continue; float d = float.MaxValue; float2 au = default;
                    for (int i = 0, j = q.Length - 1; i < q.Length; j = i++) { float2 e = q[i] - q[j], m = q[j] + e * math.saturate(math.dot(p - q[j], e) / math.lengthsq(e)); if (math.distance(p, m) < d) { d = math.distance(p, m); au = m; } }
                    if (d < 40) vus.Add((d, p, au));
                }
                vus.Sort((a, b) => a.d.CompareTo(b.d)); var pris = new List<float2>();
                foreach (var (d, de, bord) in vus)
                {
                    if (pris.Count >= 4) break; float2 au = bord + math.normalize(milieu - bord) * (2.5f + 2.2f * pris.Count); if (pris.Any(p => math.distance(p, au) < 11) || Coupe(de, au)) continue;
                    pris.Add(au); sentes.Add((de, au));
                }
                DansLesSillons(c, q, pris);
            }
            return sentes;
        }
        // Les places d'un champ, un pas de neuf mètres entre elles : on y va tout droit depuis la sente la plus proche.
        void DansLesSillons(int c, float2[] q, List<float2> sentes)
        {
            const float PAS = 9; const int AU_PLUS = 16; if (sentes.Count == 0) return; float2 bas = q.Aggregate(math.min), haut = q.Aggregate(math.max); var r = new Random(Graine(c, 73)); var places = new List<(float d, float2 p, float2 de)>();
            for (float y = bas.y + PAS / 2; y < haut.y; y += PAS) for (float x = bas.x + PAS / 2; x < haut.x; x += PAS)
            {
                float2 p = new float2(x, y) + r.NextFloat2(-2.6f, 2.6f); if (math.length(p) > BOUT_DU_MONDE || !Dedans(q, p) || Bord(q, p) < 2.5f) continue; var de = sentes.OrderBy(s => math.distancesq(s, p)).First(); float d = math.distance(de, p);
                if (d < 75 && !Coupe(de, p)) places.Add((d, p, de));
            }
            places.Sort((a, b) => a.d.CompareTo(b.d)); int pas = math.max(1, places.Count / AU_PLUS); float tour = r.NextFloat(0, 2 * math.PI); // un même rang avance dans le même sens
            for (int k = 0; k < places.Count; k += pas)
            {
                var (d, p, de) = places[k]; int n = math.max(1, (int)math.ceil(d / 1.5f)); var entree = new float3[n]; for (int i = 0; i < n; i++) entree[i] = Au(math.lerp(de, p, (i + 1f) / n));
                Champs.Add(new Halte { sorte = "champ", nom = site.Champs[c].Culture, abord = de, ou = Au(p), cap = tour + r.NextFloat(-0.35f, 0.35f), entree = entree, lot = c });
            }
        }
        static bool Dedans(float2[] c, float2 p) { bool d = false; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) if (c[i].y > p.y != c[j].y > p.y && p.x < (c[j].x - c[i].x) * (p.y - c[i].y) / (c[j].y - c[i].y) + c[i].x) d = !d; return d; }
        static float Bord(float2[] c, float2 p) { float m = 1e9f; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) { float2 e = c[i] - c[j]; m = math.min(m, math.distance(p, c[j] + e * math.saturate(math.dot(p - c[j], e) / math.lengthsq(e)))); } return m; }
        // Le point de rue ou de sentier le plus proche d'où l'on vient tout droit, sans rien traverser.
        bool Rejoindre(float2 p, float portee, out float2 rue)
        {
            var vus = new List<(float d, float2 p)>(); foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) { float2 a = P(r.Axe[i]), b = P(r.Axe[i + 1]); int n = (int)math.ceil(math.distance(a, b) / 2); for (int k = 0; k < n; k++) { float2 q = math.lerp(a, b, k / (float)n); float d = math.distance(p, q); if (d < portee) vus.Add((d, q)); } }
            foreach (var t in traces) foreach (var pas in t) { float d = math.distance(p, pas.ou); if (d < portee) vus.Add((d, pas.ou)); }
            vus.Sort((a, b) => a.d.CompareTo(b.d)); foreach (var (_, q) in vus) if (!Coupe(p, q)) { rue = q; return true; }
            rue = p; return false;
        }
        const float FROLE = 0.4f; // plus près, une épaule touche
        bool Coupe(float2 a, float2 b) { int n = math.max(1, (int)math.ceil(math.distance(a, b) / 0.5f)); for (int k = 0; k <= n; k++) if (pres.Touche(math.lerp(a, b, k / (float)n), FROLE)) return true; return false; }

        // Ce qui arrête, rangé par carreaux de terrain : une ville a des milliers d'objets, et l'on ne regarde que ceux d'à côté.
        internal sealed class Carreaux
        {
            const float COTE = 6; readonly Dictionary<int2, List<Emprise>> cases = new Dictionary<int2, List<Emprise>>();
            // `portee` : de combien on pourra demander à la ronde.
            public Carreaux(List<Emprise> tout, float portee)
            {
                foreach (var m in tout)
                {
                    m.Bords(out float2 bas, out float2 haut);
                    int2 a = (int2)math.floor((bas - portee) / COTE), b = (int2)math.floor((haut + portee) / COTE); for (int y = a.y; y <= b.y; y++) for (int x = a.x; x <= b.x; x++) { var c = new int2(x, y); if (!cases.TryGetValue(c, out var l)) cases[c] = l = new List<Emprise>(); l.Add(m); }
                }
            }
            public bool Touche(float2 p, float d) { if (cases.TryGetValue((int2)math.floor(p / COTE), out var l)) foreach (var m in l) if (m.Distance(p) < d) return true; return false; }
            // Vrai si quelque chose dépasse dans ce rectangle.
            public bool Touche(Emprise e)
            {
                e.Bords(out float2 bas, out float2 haut); int2 a = (int2)math.floor(bas / COTE), b = (int2)math.floor(haut / COTE);
                for (int y = a.y; y <= b.y; y++) for (int x = a.x; x <= b.x; x++) if (cases.TryGetValue(new int2(x, y), out var l)) foreach (var m in l) if (Emprise.Touchent(m, e)) return true; return false;
            }
        }
        // De quoi venir de la rue au sol d'un chantier : de son bord, ou de plus loin quand un mur ou un échafaudage le tient.
        void Desservir(Emprise a, List<(float2, float2)> sentes)
        {
            float fond = a.bornes.w - a.bornes.y; foreach (float z in new[] { 0.8f, fond - 0.8f, fond / 2 }) foreach (float part in new[] { 0.5f, 0.2f, 0.8f }) { float2 p = a.Ou(math.lerp(a.bornes.x, a.bornes.z, part), a.bornes.y + z); if (Rejoindre(p, 60, out var rue)) { sentes.Add((p, rue)); return; } }
        }

        // Des groupes qui causent, là où l'on a la place de s'arrêter sans barrer le passage.
        readonly List<float2> causes = new List<float2>();
        bool Causer(float2 p, uint graine)
        {
            foreach (var c in causes) if (math.distance(c, p) < 5.5f) return false; if (Voies.Aise(p) < 0.9f) return false; var r = new Random(graine); int n = r.NextFloat() < 0.35f ? 3 : 2; float tour = r.NextFloat(0, 2 * math.PI); var eux = new List<Halte>();
            for (int k = 0; k < n; k++) { math.sincos(tour + k * 2 * math.PI / n, out float s, out float c); var h = Tenir("causette", null, p + new float2(s, c) * (n == 2 ? 0.46f : 0.6f), p); if (h == null) return false; h.lot = causes.Count; eux.Add(h); }
            Causettes.AddRange(eux); causes.Add(p); return true;
        }
        void SurLaPlace()
        {
            var place = site.Place.Select(P).ToArray(); if (place.Length < 3) return; float2 bas = place.Aggregate(math.min), haut = place.Aggregate(math.max); var r = new Random(Graine(7, 71));
            for (int k = 0; k < 90 && causes.Count < 16; k++) Causer(r.NextFloat2(bas, haut), Graine(k, 72));
            for (int k = 0; k < 90 && jeux.Count < 9; k++) Jouer(r.NextFloat2(bas, haut), Graine(k, 74));
        }

        // Une ronde d'enfants : trois places sur un même tour, qu'ils courent dans le même sens sans jamais se rejoindre.
        readonly List<float2> jeux = new List<float2>();
        void Jouer(float2 p, uint graine)
        {
            if (jeux.Any(j => math.distance(j, p) < 10) || causes.Any(c => math.distance(c, p) < 5)) return; var r = new Random(graine); float2 allonge = r.NextFloat2(0.8f, 1.25f); float tour = r.NextFloat(0, 2 * math.PI);
            foreach (float rayon in new[] { 5.5f, 4f, 2.8f, 2f, 1.5f })
            {
                var points = new float2[12]; for (int k = 0; k < 12; k++) { math.sincos(k * math.PI / 6, out float s, out float c); float2 q = new float2(s, c) * allonge * rayon * r.NextFloat(0.86f, 1.12f); math.sincos(tour, out s, out c); points[k] = p + new float2(q.x * c - q.y * s, q.x * s + q.y * c); }
                var eux = new List<Halte>(); for (int e = 0; e < 3; e++) { var ronde = Voies.Relier(Enumerable.Range(0, 13).Select(k => points[(k + e * 4) % 12]).ToList()); if (ronde == null) break; float2 d = points[e * 4]; eux.Add(new Halte { sorte = "jeu", abord = d, ou = Au(d), cap = Cap(p - d), lot = jeux.Count, ronde = ronde }); }
                if (eux.Count == 3) { Jeux.AddRange(eux); jeux.Add(p); return; }
            }
        }
        void DansLesRues()
        {
            var r = new Random(Graine(8, 71));
            foreach (var rue in site.Rues)
            {
                if (rue.Sorte == "sentier") continue; bool chemin = rue.Sorte == "chemin"; float fait = r.NextFloat(4, 14);
                for (int i = 0; i + 1 < rue.Axe.Length; i++)
                {
                    float2 a = P(rue.Axe[i]), b = P(rue.Axe[i + 1]), d = math.normalizesafe(b - a); float l = math.distance(a, b); if (chemin && math.length(a) > 330) break;
                    for (; fait < l; fait += r.NextFloat(24, 44) * (chemin ? 3 : 1))
                    {
                        float2 p = a + d * fait, cote = new float2(-d.y, d.x) * (r.NextBool() ? 1 : -1) * math.max(0, rue.LargeurM / 2 - 1.5f);
                        uint graine = r.NextUInt(1, uint.MaxValue); if (r.NextFloat() < 0.6f) Causer(p + cote, graine); else Jouer(p, graine);
                    }
                    fait -= l;
                }
            }
        }
    }
}
