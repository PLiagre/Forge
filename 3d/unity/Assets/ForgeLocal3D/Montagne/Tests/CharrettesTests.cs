using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // Les charrettes de la même ville : ce qu'elles portent, à quelle heure, par où elles roulent, et ce qu'elles ne touchent jamais. Elles se
    // jugent d'après les pièces que Blender a faites et la ville telle qu'elle se dresse, pas d'après la grille qui a tracé leur route.
    public sealed partial class GensDeLaCiteTests
    {
        static IReadOnlyList<Charrette> Elles { get { Assert.GreaterOrEqual(peuple.Charrettes.Count, 4, "pas assez de charrettes pour juger"); return peuple.Charrettes; } }
        static string Dite(Charrette c) => "charrette de " + string.Join(", ", c.portees.Select(x => x.quoi).Distinct());

        // ---------- Ce qu'elle occupe ----------

        // Une pièce telle que Blender l'a faite : un point tous les huit centimètres sur chacune de ses faces.
        static readonly ConcurrentDictionary<int, float3[]> semis = new ConcurrentDictionary<int, float3[]>();
        static float3[] Semis(int piece) => semis.GetOrAdd(piece, _ =>
        {
            const float PAS = 0.08f; var q = kit.tranches[piece * KitDeMontagne.NIVEAUX]; var points = new List<float3>();
            for (int t = q.triangle; t < q.triangle + q.indices; t += 3)
            {
                float3 a = kit.positions[q.sommet + kit.indices[t]], b = kit.positions[q.sommet + kit.indices[t + 1]] - a, c = kit.positions[q.sommet + kit.indices[t + 2]] - a; int n = math.max(1, (int)math.ceil(math.max(math.length(b - c), math.max(math.length(b), math.length(c))) / PAS));
                for (int i = 0; i <= n; i++) for (int j = 0; j <= n - i; j++) points.Add(a + b * (i / (float)n) + c * (j / (float)n));
            }
            return points.ToArray();
        });
        // Un attelage vu du dessus, d'après ses pièces : une tranche tous les vingt centimètres, du cul de la caisse au nez de la bête, où la dernière s'arrête. En x ce
        // qu'on a devant l'essieu, en z ce qu'on a à gauche.
        static float4[] tranches;
        static float4[] Tranches()
        {
            if (tranches != null) return tranches; const float PAS = 0.2f; var larges = new SortedDictionary<int, float2>(); var bouts = new float2(float.MaxValue, float.MinValue); var roue = new float3(Attelage.VOIE, Attelage.ROUE, 0);
            foreach (var (piece, ou) in new[] { ("attelage_caisse", default), ("attelage_roue", roue), ("attelage_roue", new float3(-roue.x, roue.y, 0)), ("attelage_cheval_0", new float3(0, 0, -Attelage.TIMON)) })
                foreach (var p in Semis(kit.Rang(piece))) { int k = (int)math.floor(-(p.z + ou.z) / PAS); float x = p.x + ou.x; bouts = new float2(math.min(bouts.x, -(p.z + ou.z)), math.max(bouts.y, -(p.z + ou.z))); larges[k] = larges.TryGetValue(k, out var l) ? new float2(math.min(l.x, x), math.max(l.y, x)) : x; }
            tranches = larges.Select(l => new float4(l.Key * PAS, l.Value.x, (l.Key + 1) * PAS, l.Value.y)).ToArray(); tranches[0].x = bouts.x; tranches[tranches.Length - 1].z = bouts.y; Assert.AreEqual(5.0f, tranches[tranches.Length - 1].z - tranches[0].x, 0.6f, "la longueur d'un attelage"); Assert.AreEqual(2.09f, tranches.Max(q => q.w - q.y), 0.05f, "sa largeur, d'un bout d'essieu à l'autre"); return tranches;
        }
        // Ce qu'il y a d'un point à lui, négatif s'il est dessous.
        static float Loin(float2 p, float2 ou, float2 sens) { float2 q = p - ou; q = new float2(math.dot(q, sens), math.dot(q, Attelage.Gauche(sens))); float d = 1e3f; foreach (var e in Tranches()) { float2 h = math.abs(q - (e.xy + e.zw) / 2) - (e.zw - e.xy) / 2; d = math.min(d, math.length(math.max(h, 0)) + math.min(math.cmax(h), 0)); } return d; }

        // Tout ce qu'occupent des attelages, un tous les dix centimètres de leur route, rangé par case d'un mètre.
        sealed class Balayage
        {
            public readonly List<(float2 ou, float2 sens, string qui)> places = new List<(float2, float2, string)>(); readonly Dictionary<int2, List<int>> cases = new Dictionary<int2, List<int>>();
            public void Ajouter(float2 ou, float2 sens, string qui)
            {
                Attelage.Emprise(ou, sens, 0.1f).Bords(out float2 bas, out float2 haut); int2 c0 = (int2)math.floor(bas), c1 = (int2)math.floor(haut); for (int y = c0.y; y <= c1.y; y++) for (int x = c0.x; x <= c1.x; x++) { var c = new int2(x, y); if (!cases.TryGetValue(c, out var l)) cases[c] = l = new List<int>(); l.Add(places.Count); } places.Add((ou, sens, qui));
            }
            public static Balayage De(IEnumerable<Charrette> eux)
            {
                var b = new Balayage(); foreach (var c in eux) { int k = 0; float2 avant = float.MaxValue; for (float t = c.journee[0].debut; t < c.fin; t += 0.05f) { var a = c.Voir(t, ref k); if (math.distance(a.ou.xz, avant) < 0.09f) continue; avant = a.ou.xz; b.Ajouter(avant, a.sens, Dite(c)); } } return b;
            }
            public bool Pres(float2 p, float rayon) { int2 c0 = (int2)math.floor(p - rayon), c1 = (int2)math.floor(p + rayon); for (int y = c0.y; y <= c1.y; y++) for (int x = c0.x; x <= c1.x; x++) if (cases.ContainsKey(new int2(x, y))) return true; return false; }
            // Qui passe sur ce point ; −1 si nulle ne l'approche à moins de `marge`.
            public int Sur(float2 p, float marge = 0)
            {
                if (cases.TryGetValue((int2)math.floor(p), out var l)) foreach (int i in l) { var (ou, sens, _) = places[i]; float2 q = p - ou; float x = math.dot(q, sens); if (x > -1.5f && x < 4.1f && math.abs(math.dot(q, Attelage.Gauche(sens))) < 1.2f && Loin(p, ou, sens) < marge) return i; } return -1;
            }
        }

        // Ce que touchent ces attelages dans la ville qui se dresse : chaque pièce des maisons, des ouvrages et des objets, à hauteur de
        // charrette, puis les murs, les arbres et l'eau. Ce qui passe au-dessus d'elle, un étage ou une enseigne, ne la gêne pas.
        static List<string> Touches(Balayage eux, out int juges)
        {
            const float BAS = 0.25f, HAUT = 1.75f; var fautes = new ConcurrentBag<string>(); int points = 0; var s = CiteDeMontagneTests.Site();
            void Piece(int rang, Func<float3, float3> vers, float2 milieu, float rayon, string quoi)
            {
                if (!eux.Pres(milieu, rayon)) return; int vus = 0; foreach (var p in Semis(rang)) { var q = vers(p); float h = q.y - sol(q.x, q.z); if (h < BAS || h > HAUT) continue; vus++; int i = eux.Sur(q.xz); if (i < 0) continue; fautes.Add(eux.places[i].qui + " en " + eux.places[i].ou + " touche " + kit.Piece(rang).nom + " de " + quoi + " en " + q); break; } System.Threading.Interlocked.Add(ref points, vus);
            }
            float Rayon(int rang, float grand) { var p = kit.Piece(rang); return grand * math.length(math.max(math.abs(((float3)p.bas).xz), math.abs(((float3)p.haut).xz))); }
            Parallel.ForEach(poses, b =>
            {
                var tourne = quaternion.RotateY(math.radians(b.lacet)); string quoi = b.nom ?? "lot " + b.lot; if (b.maison.poses.Count == 0) { var e = Emprise.De(b.ou.xz, b.lacet, b.maison.emprise.xy, b.maison.emprise.zw); for (float x = e.bornes.x; x <= e.bornes.z; x += 0.1f) for (float z = e.bornes.y; z <= e.bornes.w; z += 0.1f) { int i = eux.Sur(e.Ou(x, z)); System.Threading.Interlocked.Increment(ref points); if (i >= 0) { fautes.Add(eux.places[i].qui + " en " + eux.places[i].ou + " touche l'enceinte en " + e.Ou(x, z)); return; } } return; }
                foreach (var p in b.maison.poses) { var tour = quaternion.RotateY(p.angle); float3 Vers(float3 v) { v = math.mul(tour, v * p.echelle) + p.ou + new float3(0, p.pente * v.x, 0); v.x *= b.etire; return math.mul(tourne, v) + b.ou; } Piece(p.piece, Vers, Vers(0).xz, Rayon(p.piece, math.cmax(p.echelle) * b.etire), quoi); }
            });
            Parallel.ForEach(rangement.Details, d =>
            {
                int rang = kit.Rang(d.piece); float un = d.taille == 0 ? 1 : d.taille, long_ = d.etire == 0 ? un : un * d.etire; var tourne = quaternion.RotateY(math.radians(d.cap)); Piece(rang, v => math.mul(tourne, new float3(v.x * long_, v.y * un + d.pente * v.x * long_, v.z * un)) + d.ou, d.ou.xz, Rayon(rang, math.max(un, long_)), d.raison);
            });
            foreach (var o in s.Communs) if (CiteDeMontagne.OBJETS.Contains(o.Sorte)) { int rang = kit.Rang(o.Sorte); var tourne = quaternion.RotateY(math.radians(o.Cap)); var ou = new float3(o.Milieu.x, sol(o.Milieu.x, o.Milieu.y), o.Milieu.y); Piece(rang, v => math.mul(tourne, v) + ou, ou.xz, Rayon(rang, 1), o.Nom); }
            foreach (var a in ScenesDeLaCiteTests.Arbres()) { points++; int i = eux.Sur(a, 0.15f); if (i >= 0) fautes.Add(eux.places[i].qui + " en " + eux.places[i].ou + " touche un arbre en " + a); }
            // Ses roues et les pieds de sa bête restent au sec : sur un pont, entre ses parapets.
            var eau = s.Eau.Select(p => new float2(p.x, p.y)).ToArray(); var ponts = LieuxDeLaCite.Ponts(s).Select(p => Emprise.De(new float2(p.Milieu.x, p.Milieu.y), p.Cap, new float2(-p.Arches * Ouvrages.ARCHE / 2 - 1.5f, -2.05f), new float2(p.Arches * Ouvrages.ARCHE / 2 + 1.5f, 2.05f))).ToList();
            foreach (var (ou, sens, qui) in eux.places) foreach (var p in new[] { new float2(0, 1.05f), new float2(0, -1.05f), new float2(1.8f, 0.45f), new float2(1.8f, -0.45f), new float2(2.9f, 0.45f), new float2(2.9f, -0.45f) })
            {
                float2 q = ou + sens * p.x + Attelage.Gauche(sens) * p.y; for (int j = 0; j + 1 < eau.Length; j++) { float2 a = eau[j], v = eau[j + 1] - a; if (math.distance(q, a + v * math.saturate(math.dot(q - a, v) / math.lengthsq(v))) < s.LargeurDeLEau / 2 && !ponts.Any(o => o.Distance(q) <= 0)) { fautes.Add(qui + " en " + ou + " est dans la rivière"); break; } }
            }
            juges = points; return fautes.OrderBy(f => f, StringComparer.Ordinal).ToList();
        }

        [Test]
        public void Une_charrette_ne_touche_ni_mur_ni_maison_ni_objet()
        {
            var eux = Balayage.De(Elles); Assert.Greater(eux.places.Count, 20000, "elles ne roulent guère"); var fautes = Touches(eux, out int juges); Debug.Log("CHARRETTES : " + Elles.Count + ", " + eux.places.Count + " places, " + juges + " points de la ville, " + fautes.Count + " fautes"); Assert.Greater(juges, 100000);
            // Le même juge voit bien une charrette qui irait tout droit de sa route à sa première porte.
            var droit = new Balayage(); float2 a = Elles[0].journee[0].roule.ou[0].xz, b = Elles[0].journee[0].roule.ou.Last().xz, sens = math.normalize(b - a); for (float x = 0; x < math.distance(a, b); x += 0.1f) droit.Ajouter(a + sens * x, sens, "tout droit"); Assert.Greater(Touches(droit, out _).Count, 40, "le juge ne voit pas les murs");
            Assert.IsEmpty(fautes.Take(12), fautes.Count + " choses touchées");
        }

        // ---------- Ses roues ----------

        // Le point d'une roue qui touche le sol n'y glisse pas, ni devant, ni derrière, ni de côté : elle tourne de ce que la charrette avance,
        // même dans un tour, où l'une en fait plus que l'autre. Et elle touche le sol, quelle que soit la pente.
        [Test]
        public void Ses_roues_tournent_de_ce_qu_elle_avance()
        {
            Assert.AreEqual(Attelage.ROUE, Semis(kit.Rang("attelage_roue")).Max(p => math.length(p.yz)), 0.002f, "le rayon de la roue n'est pas celui de sa pièce"); const float DT = 0.02f; int vus = 0, tours = 0; float pire = 0, haut = 0; string ou = null; Func<float2, float> altitude = lieux.Altitude;
            foreach (var c in Elles)
            {
                int k = 0; for (float t = c.journee[0].debut + 1; t < c.fin - 1; t += 0.37f)
                {
                    var a = c.Voir(t, ref k); if (a.roule == null || a.allure < 0.2f) continue; int k1 = k; var b = c.Voir(t + DT, ref k1); if (k1 != k) continue; var m = Montage.De(a, altitude); var n = Montage.De(b, altitude); float fait = math.distance(a.ou.xz, b.ou.xz); Assert.Greater(fait, 0.1f * DT); vus++; if (math.distance(a.sens, b.sens) > 0.1f * fait) tours++;
                    foreach (var (moyeu, tourne, plusTard, tournee) in new[] { (m.gauche, m.roueGauche, n.gauche, n.roueGauche), (m.droite, m.roueDroite, n.droite, n.roueDroite) })
                    {
                        float3 bas = 0; float pres = float.MaxValue; for (int j = 0; j < 360; j++) { math.sincos(j * math.PI / 180, out float s, out float o); var p = new float3(0, s, o) * Attelage.ROUE; var q = moyeu + math.mul(tourne, p); if (q.y > moyeu.y) continue; float h = q.y - altitude(q.xz); if (h < pres) { pres = h; bas = p; } } // celui de sa jante qui touche le sol
                        float3 ici = moyeu + math.mul(tourne, bas), apres = plusTard + math.mul(tournee, bas); haut = math.max(haut, math.abs(pres)); float ripe = math.distance(ici.xz, apres.xz) / fait; if (ripe > pire) { pire = ripe; float2 e = (apres.xz - ici.xz) / fait; ou = Dite(c) + " à " + t + " s en " + a.ou.xz + ", en long " + math.dot(e, a.sens) + ", en travers " + math.dot(e, Attelage.Gauche(a.sens)); }
                    }
                }
            }
            Debug.Log("ROUES : " + vus + " instants, dont " + tours + " dans un tour ; ripe au pire de " + (pire * 100).ToString("0.0") + " % (" + ou + "), à " + (haut * 100).ToString("0.0") + " cm du sol"); Assert.Greater(vus, 5000); Assert.Greater(tours, 500); Assert.Less(pire, 0.08f, "une roue glisse"); Assert.Less(haut, 0.05f, "une roue s'enfonce ou décolle");
        }

        // Elle n'avance que devant elle, au pas d'une bête, sans à-coup ; elle ne pivote jamais sur place.
        [Test]
        public void Elle_avance_au_pas_et_sans_a_coup()
        {
            const float DT = 0.1f; int vus = 0; float vite = 0, coup = 0;
            foreach (var c in Elles)
            {
                int k = 0; float avant = float.NaN; var a = c.Voir(c.journee[0].debut, ref k); for (float t = c.journee[0].debut + DT; t < c.fin; t += DT)
                {
                    var b = c.Voir(t, ref k); float2 v = (b.ou.xz - a.ou.xz) / DT; float allure = math.length(v); if (allure > 0.05f) { vus++; Assert.Greater(math.dot(v / allure, a.sens + b.sens) / 2, 0.98f, Dite(c) + " glisse de côté à " + t + " s"); } Assert.Less(math.length(b.sens - a.sens), 0.05f + allure * DT * 1.1f, Dite(c) + " pivote sur place à " + t + " s"); Assert.Less(math.abs(b.ou.y - a.ou.y), 0.02f + allure * DT * 0.5f, Dite(c) + " saute une marche à " + t + " s"); vite = math.max(vite, allure); if (!float.IsNaN(avant)) coup = math.max(coup, math.abs(allure - avant) / DT); avant = allure; a = b;
                }
            }
            Debug.Log("ALLURE : au plus " + vite.ToString("0.00") + " m/s, " + coup.ToString("0.00") + " m/s² sur " + vus + " instants"); Assert.Greater(vus, 10000); Assert.Less(vite, 1.4f); Assert.Less(coup, 0.8f);
        }

        // ---------- Son heure ----------

        [Test]
        public void Des_charrettes_roulent_le_jour_et_aucune_la_nuit()
        {
            var dit = new System.Text.StringBuilder("ELLES :"); int milieu = 0, roulent = 0; List<Allant> A(float t) => peuple.Charrettes.Select(c => { int k = 0; return c.Voir(t, ref k); }).Where(a => a.dehors).ToList();
            for (float h = 6; h <= 20; h += 0.25f)
            {
                var la = A(math.min(PeupleDeLaCite.A(h), PeupleDeLaCite.JOUR)); int roulent_ = la.Count(a => a.allure > 0.1f); dit.Append(" " + h + " h " + la.Count + "/" + roulent_ + ";"); Assert.LessOrEqual(la.Count, 8, "un convoi à " + h + " h"); if (h < 6.4f || h > 19) Assert.IsEmpty(la, "une charrette dehors à " + h + " h, dans la nuit"); if (h >= 9 && h <= 16) { milieu += la.Count; roulent += roulent_; }
            }
            Debug.Log(dit.ToString()); Assert.GreaterOrEqual(Elles.Count, 5); Assert.Greater(milieu / 29f, 3, "trop peu de charrettes en plein jour"); Assert.Greater(roulent / 29f, 1.5f, "elles ne roulent guère"); foreach (var c in Elles) { Assert.Greater(c.journee[0].debut, PeupleDeLaCite.A(6.3f)); Assert.Less(c.fin, PeupleDeLaCite.A(19.1f)); }
        }

        // Une ville affamée en voit moins ; une ville assiégée, plus une seule.
        [Test]
        public void Moins_de_charrettes_quand_la_ville_a_faim_et_aucune_quand_on_l_assiege()
        {
            var m = Metiers(); m.Vivres.FaimJours = 20; m.Vivres.DetteJours = 9; m.Vivres.ReserveJours = -9; var faim = new PeupleDeLaCite(chemins, m, vitesses); Assert.Greater(faim.Charrettes.Count, 0); Assert.LessOrEqual(faim.Charrettes.Count, Elles.Count * 0.7f, "la faim n'y change rien");
            m = Metiers(); foreach (var x in m.Metiers) { x.Arret = "hors_les_murs"; } foreach (var a in m.Ateliers) { a.Ouvert = false; a.Arret = "hors_les_murs"; a.FaitKg = 0; } var siege = new PeupleDeLaCite(chemins, m, vitesses); Assert.IsEmpty(siege.Charrettes, "elles passent à travers l'assiégeant"); Assert.Greater(siege.Gens.Count, 1000);
        }

        // ---------- Ce qu'elle porte ----------

        // Chaque charge vient d'un atelier qui a travaillé hier ou d'un chantier, et va où le monde l'attend : jamais un kilo de plus que ce qu'il
        // y a fait ou employé, à une charge d'homme près. Ce qu'elle mène à la halle, personne n'y porte plus.
        [Test]
        public void Elle_ne_porte_que_ce_que_le_monde_donne()
        {
            var m = Metiers(); var dit = new System.Text.StringBuilder("PORTÉES :"); double Flux(string poste, string bien) => m.Flux.TryGetValue(poste, out var b) && b.TryGetValue(bien, out double kg) ? kg : 0; double Employe(AtelierLu a, string matiere, string produit) => a.FaitKg * Flux("employe", matiere) / Flux("fait", produit);
            var produits = new Dictionary<string, string> { { "moulin", "farine" }, { "scierie", "planches" } }; var ouverts = m.Ateliers.Where(a => a.Ouvert && a.FaitKg > 0).ToList(); int choses = 0;
            foreach (var g in Elles.SelectMany(c => c.portees).GroupBy(x => (cle: x.atelier.Lot + x.atelier.Commun, x.quoi, x.sort)))
            {
                var a = ouverts.Single(q => q.Lot + q.Commun == g.Key.cle); double kg = g.Sum(x => x.charges) * PeupleDeLaCite.CHARGE_KG, au; string quoi = g.Key.quoi; bool halle = quoi == "farine" || quoi == "planches"; choses++;
                if (halle) { Assert.AreEqual(quoi, produits[a.Usage], a.Usage + " n'en fait pas"); au = a.FaitKg; }
                else if (quoi == "grain") { Assert.AreEqual("moulin", a.Usage); au = Employe(a, "grain", "farine"); }
                else if (quoi == "bois") { Assert.AreEqual("scierie", a.Usage); au = Employe(a, "bois", "planches"); }
                else if (quoi == "fagots") { Assert.AreEqual("four", a.Usage); au = Employe(a, "fagots", "pain"); }
                else { Assert.AreEqual("charbon", quoi); Assert.AreEqual("forge", a.Usage); au = ouverts.Where(q => q.Usage == "forge").Sum(q => Employe(q, "charbon", "outils") + Employe(q, "fer", "outils")); }
                dit.Append(" " + a.Usage + " " + (a.Commun ?? a.Lot.ToString()) + (g.Key.sort ? " donne " : " reçoit ") + kg + " kg de " + quoi + " sur " + au.ToString("0") + " ;"); Assert.Less(kg, au + PeupleDeLaCite.CHARGE_KG, a.Usage + " : plus de " + quoi + " que le monde n'en donne"); Assert.Greater(kg, 0);
                foreach (var x in g) if (x.porte.lot >= 0) Assert.IsTrue(ouverts.Any(q => q.Lot == x.porte.lot && q.Usage == a.Usage), quoi + " à la porte du lot " + x.porte.lot + ", qui n'en a que faire");
                // Tout ce qu'on lui a pris arrive à la halle, et ce qu'elle y laisse vient de lui.
                if (halle || quoi == "grain") Assert.AreEqual(0, g.Key.sort ? g.Sum(x => x.charges) - Elles.SelectMany(c => c.portees).Where(x => x.atelier == g.First().atelier && x.quoi == quoi && !x.sort).Sum(x => x.charges) : 0, "une charge perdue en route");
                if (!halle || !g.Key.sort) continue; int k = m.Ateliers.FindIndex(q => q.Lot == a.Lot && q.Commun == a.Commun); var porteurs = peuple.Gens.Where(p => p.atelier == k).ToList(); int voyages = porteurs.Sum(p => p.journee.Count(e => e.chemin != null && !e.retour && e.dit != null && e.dit.EndsWith("à la halle", StringComparison.Ordinal) && e.dit.StartsWith("Porte", StringComparison.Ordinal))); dit.Append(" encore " + voyages + " à dos d'homme ;"); Assert.LessOrEqual((voyages - porteurs.Count) * PeupleDeLaCite.CHARGE_KG, math.max(0, a.FaitKg - kg), a.Usage + " : la même charge portée deux fois");
            }
            Debug.Log(dit.ToString()); Assert.GreaterOrEqual(choses, 5); Assert.IsTrue(Elles.Any(c => c.portees.Any(x => x.quoi == "farine")), "le moulin n'a pas sa charrette"); Assert.GreaterOrEqual(Elles.SelectMany(c => c.portees).Select(x => x.quoi).Distinct().Count(), 4, "elles portent toutes la même chose");
        }

        // Elle paraît pleine ou vide selon ce qu'elle a pris ; on la vide et on la charge une charge après l'autre, à la porte de qui l'attend.
        [Test]
        public void On_la_charge_et_on_la_vide_a_la_porte()
        {
            int prises = 0; foreach (var c in Elles)
            {
                int k = 0, avant = 0, e = 0; float2 cul = 0; for (float t = c.journee[0].debut; t < c.fin; t += 0.1f)
                {
                    var a = c.Voir(t, ref k); if (t == c.journee[0].debut) avant = a.nombre; Assert.IsTrue(a.nombre >= 0 && a.nombre <= PeupleDeLaCite.PLEINE); if (a.nombre > 0) Assert.IsTrue(Montage.CHARGES.ContainsKey(a.charge), "on ne sait pas charger « " + a.charge + " »"); if (a.nombre == avant) continue;
                    Assert.IsNull(a.roule, "une charge saute de la charrette qui roule"); Assert.LessOrEqual(math.abs(a.nombre - avant), 1, "deux charges à la fois"); avant = a.nombre; prises++; int j = 0; var lui = PeupleDeLaCite.Voir(c.meneur, t, ref j); cul = a.ou.xz - a.sens * Attelage.DERRIERE; Assert.IsTrue(lui.dehors); Assert.Less(math.distance(lui.ou.xz, cul), 0.8f, "une charge bouge et son meneur n'y est pas");
                }
                Assert.AreEqual(c.portees.Sum(x => x.charges), c.journee.Sum(x => x.quand?.Length ?? 0), "ce qu'elle dit porter n'est pas ce qu'on lui prend"); foreach (var x in c.journee.Where(x => x.roule == null)) e++; Assert.GreaterOrEqual(e, 1, "elle ne s'arrête nulle part");
            }
            Assert.Greater(prises, 40); foreach (var (quoi, (piece, places)) in Montage.CHARGES)
            {
                Assert.GreaterOrEqual(places.Length, PeupleDeLaCite.PLEINE, quoi); foreach (var q in places) foreach (var p in Semis(kit.Rang(piece))) { var v = math.mul(quaternion.RotateY(q.w), p) + q.xyz; Assert.Less(math.abs(v.x), 0.68f, quoi + " dépasse des ridelles"); Assert.Greater(v.z, -1.28f, quoi + " pousse la ridelle de devant"); Assert.Less(v.z, Attelage.DERRIERE + 0.2f, quoi + " traîne derrière"); Assert.Greater(v.y, 0.82f, quoi + " traverse le plancher"); }
            }
        }

        // ---------- Les gens et elle ----------

        // À nul instant quelqu'un n'est sous une charrette, ni contre elle quand elle roule : on s'est écarté, on l'a laissée passer. Sans cela,
        // des dizaines de gens l'auraient traversée.
        static int Dessous(IReadOnlyList<Charrette> elles, IReadOnlyList<Personne> gens, List<string> fautes)
        {
            const float PAS = 0.2f; int n = (int)(PeupleDeLaCite.JOUR / PAS); var la = elles.Select(c => { var r = new Allant[n]; int k = 0; for (int i = 0; i < n; i++) r[i] = c.Voir(i * PAS, ref k); return r; }).ToArray(); var vues = new ConcurrentBag<string>(); int pris = 0;
            Parallel.ForEach(gens, p =>
            {
                int k = 0; bool mal = false; for (int i = 0; i < n; i++)
                {
                    var v = PeupleDeLaCite.Voir(p, i * PAS, ref k); if (!v.dehors) continue; for (int c = 0; c < la.Length; c++)
                    {
                        var a = la[c][i]; if (!a.dehors || math.distancesq(a.ou.xz, v.ou.xz) > 25) continue; float marge = p.charrette == elles[c] ? 0.05f : a.roule != null ? 0.22f : 0.08f, d = Loin(v.ou.xz, a.ou.xz, a.sens); if (d >= marge) continue; mal = true;
                        vues.Add(p.poste + " « " + v.dit + " » à " + d.ToString("0.00") + " m d'une " + Dite(elles[c]) + (a.roule != null ? " qui roule" : " arrêtée") + " à " + (i * PAS).ToString("0.0") + " s en " + v.ou.xz);
                    }
                }
                if (mal) System.Threading.Interlocked.Increment(ref pris);
            });
            fautes.AddRange(vues.OrderBy(x => x, StringComparer.Ordinal)); return pris;
        }
        [Test]
        public void Nul_n_est_sous_une_charrette()
        {
            var fautes = new List<string>(); int pris = Dessous(Elles, peuple.Gens, fautes); var ecartes = peuple.Gens.Where(p => p.ecarts != null).ToList(); var gardes = ecartes.Select(p => p.ecarts).ToList(); int sans;
            try { foreach (var p in ecartes) p.ecarts = null; sans = Dessous(Elles, ecartes, new List<string>()); } finally { for (int k = 0; k < ecartes.Count; k++) ecartes[k].ecarts = gardes[k]; }
            Debug.Log("PASSANTS : " + ecartes.Count + " laissent passer une charrette, " + gardes.Sum(e => e.Length) + " fois ; " + peuple.Surpris + " sorties remises ; sans quoi " + sans + " seraient dessous ; restent " + pris); Assert.Greater(sans, 60, "elles ne croisent personne : rien n'est prouvé"); Assert.IsEmpty(fautes.Take(12), pris + " personnes sous une charrette"); Assert.LessOrEqual(peuple.Surpris, 6, "on se terre à leur passage");
        }

        // Qui s'écarte ne se range pas à la place d'un autre, ni où un autre s'est rangé ; et nul ne se tient où un meneur dépose.
        [Test]
        public void On_ne_s_ecarte_pas_a_la_place_d_un_autre()
        {
            var rangs = new int[peuple.Gens.Count]; var fautes = new HashSet<string>(); int vus = 0; for (float t = 60; t < PeupleDeLaCite.JOUR; t += 1)
            {
                var cases = new Dictionary<int2, List<(Personne p, float2 ou, string dit, bool ecarte)>>(); for (int g = 0; g < rangs.Length; g++)
                {
                    var p = peuple.Gens[g]; var i = PeupleDeLaCite.Voir(p, t, ref rangs[g]); var e = p.journee[rangs[g]]; if (!i.dehors || e.mene != null) continue; bool ecarte = p.ecarts != null && p.ecarts.Any(x => x.sorte == Ecart.ATTEND ? x.horloge.y <= t && t < x.horloge.z : x.bords.y <= t && t < x.bords.z); if (e.chemin != null && !(ecarte && p.ecarts.Any(x => x.sorte == Ecart.ATTEND && x.horloge.y <= t && t < x.horloge.z))) continue; if (ecarte) vus++;
                    var c = (int2)math.floor(i.ou.xz); for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (cases.TryGetValue(c + new int2(x, y), out var l)) foreach (var w in l) if ((ecarte || w.ecarte || p.charrette != null || w.p.charrette != null) && math.distance(w.ou, i.ou.xz) < 0.4f) fautes.Add(i.dit + (ecarte ? ", écarté" : "") + " / " + w.dit + (w.ecarte ? ", écarté" : "") + " vers " + (int)(t / 10) * 10 + " s"); if (!cases.TryGetValue(c, out var ici)) cases[c] = ici = new List<(Personne, float2, string, bool)>(); ici.Add((p, i.ou.xz, i.dit, ecarte));
                }
            }
            Assert.Greater(vus, 200, "personne ne se range : rien n'est prouvé"); Assert.IsEmpty(fautes.Take(12), fautes.Count + " places prises deux fois");
        }

        // Ni elles entre elles : elles se croisent, se suivent, se laissent passer.
        [Test]
        public void Deux_charrettes_ne_se_touchent_jamais()
        {
            var pires = new List<string>(); int proches = 0; for (int i = 0; i < Elles.Count; i++) for (int j = i + 1; j < Elles.Count; j++) { int a = 0, b = 0; for (float t = PeupleDeLaCite.A(6.3f); t < PeupleDeLaCite.A(19.1f); t += 0.2f) { var u = Elles[i].Voir(t, ref a); var v = Elles[j].Voir(t, ref b); if (!u.dehors || !v.dehors || math.distance(u.ou.xz, v.ou.xz) > 12) continue; proches++; if (Emprise.Touchent(Attelage.Emprise(u.ou.xz, u.sens), Attelage.Emprise(v.ou.xz, v.sens))) pires.Add(Dite(Elles[i]) + " et " + Dite(Elles[j]) + " à " + t + " s en " + u.ou.xz); } }
            Debug.Log("CROISÉES : " + proches + " instants à moins de douze mètres"); Assert.IsEmpty(pires.Take(6), pires.Count + " instants l'une dans l'autre"); Assert.Greater(proches, 100, "elles ne se voient jamais : rien n'est prouvé");
        }

        // Tant qu'elle roule, son meneur marche à la tête de sa bête, à sa gauche, sans la quitter ni passer dessous ; il part de chez lui et y rentre.
        [Test]
        public void Son_meneur_marche_a_la_tete_de_sa_bete()
        {
            int vus = 0; foreach (var c in Elles)
            {
                var p = c.meneur; Assert.AreSame(c, p.charrette); Assert.AreEqual("charroi", p.poste); Assert.AreEqual(PeupleDeLaCite.PAYSANS, p.metier); Assert.AreEqual(1, peuple.Gens.Count(q => q.Cle == p.Cle)); Assert.IsTrue(p.journee[0].dit == PeupleDeLaCite.AU_LOGIS && !p.journee[p.journee.Length - 1].dehors); int k = 0, j = 0;
                for (float t = c.journee[0].debut + 0.05f; t < c.fin; t += 0.5f)
                {
                    var a = c.Voir(t, ref k); if (a.roule == null) continue; var i = PeupleDeLaCite.Voir(p, t, ref j); Assert.IsTrue(i.dehors, "sa charrette roule sans lui à " + t + " s"); vus++; float2 q = i.ou.xz - a.ou.xz; float devant = math.dot(q, a.sens), gauche = math.dot(q, Attelage.Gauche(a.sens)); Assert.AreEqual(Attelage.MENEUR.x, devant, 0.25f, "à " + t + " s"); Assert.AreEqual(Attelage.MENEUR.y, gauche, 0.2f, "à " + t + " s"); Assert.Greater(Loin(i.ou.xz, a.ou.xz, a.sens), 0.1f, "il marche dans les brancards");
                    if (a.allure > 0.4f) { int j1 = j; var i1 = PeupleDeLaCite.Voir(p, t + 0.1f, ref j1); Assert.AreEqual(PeupleDeLaCite.MENER, i.geste); math.sincos(i.cap, out float s, out float o); if (i1.dehors && math.distance(i1.ou.xz, i.ou.xz) > 0.03f) Assert.Greater(math.dot(new float2(s, o), math.normalize(i1.ou.xz - i.ou.xz)), 0.7f, "il marche de travers à " + t + " s"); } Assert.AreEqual(a.presence, i.presence, 0.35f, "l'un paraît sans l'autre à " + t + " s");
                }
            }
            Assert.Greater(vus, 2000);
        }

        // Il la tient par la longe, de l'anneau du mors à sa main : elle ne s'étire ni ne ploie, et ni elle ni sa main ne passent au travers de la
        // bête, même dans un tour.
        [Test]
        public void La_longe_va_du_mors_a_la_main_de_son_meneur()
        {
            var peau = Peau(); Assert.Less(peau.Min(v => math.distance(v, PasDuCheval.MORS)), 0.015f, "la bride n'a pas d'anneau là"); var devant = peau.Where(v => v.z < -0.42f && v.y > 0.98f).ToArray(); Assert.Greater(devant.Length, 800); var ici = new float3[devant.Length]; var os = new Os[PasDuCheval.OS]; Func<float2, float> altitude = lieux.Altitude;
            var mains = PeupleDeLaCite.CORPS.Select(id => (float3)AssetDatabase.LoadAssetAtPath<CorpsDeMontagne>(RACINE + "Corps/" + id + ".corps").Trouver(PeupleDeLaCite.MENER).main).ToArray(); int vus = 0, tours = 0; float court = 9, long_ = 0, moyenne = 0, pres = 9; string ou = null, serre = null;
            foreach (var c in Elles)
            {
                int k = 0, j = 0; for (float t = c.journee[0].debut + 0.05f; t < c.fin; t += 1)
                {
                    var a = c.Voir(t, ref k); var i = PeupleDeLaCite.Voir(c.meneur, t, ref j); if (a.roule == null || i.geste != PeupleDeLaCite.MENER) continue; vus++; var m = Montage.De(a, altitude); PasDuCheval.Poser(a.roule, a.foulee, a.allure, t, m.bete, a.sens, altitude, os); var (mors, main) = m.Longe(os, i, c.meneur.taille, mains[c.meneur.corps]);
                    float2 g = Attelage.Gauche(a.sens); float3 Vers(float3 p) { float2 d = p.xz - m.bete.ou.xz; return new float3(math.dot(d, g), p.y - m.bete.ou.y, -math.dot(d, a.sens)); } float3 q0 = Vers(mors), q1 = Vers(main); float l = math.distance(q0, q1), tourne = math.degrees(math.acos(math.clamp(math.dot(new float2(math.sin(i.cap), math.cos(i.cap)), a.sens), -1, 1))); if (tourne > 15) tours++; moyenne += l; if (l < court) court = l; if (l > long_) { long_ = l; ou = t.ToString("0.0") + " s, il va à " + tourne.ToString("0") + "° d'elle"; }
                    for (int v = 0; v < devant.Length; v++) { PasDuCheval.Porter(devant[v], out int x, out int y, out float part); float3 p = Porte(os[x], x, devant[v]); if (part > 0) p = math.lerp(p, Porte(os[y], y, devant[v]), part); ici[v] = p; }
                    // Ce que la bête a de plus à gauche, là où est la main et le long de la longe.
                    foreach (float s in new[] { 1, 0.75f, 0.5f }) { float3 p = math.lerp(q0, q1, s); float flanc = float.MinValue; foreach (var v in ici) if (math.distance(v.yz, p.yz) < 0.07f) flanc = math.max(flanc, v.x); if (p.x - flanc < pres) { pres = p.x - flanc; serre = t.ToString("0.0") + " s, à " + s + ", il va à " + tourne.ToString("0") + "° d'elle"; } }
                }
            }
            Debug.Log("LONGE : " + vus + " instants, " + tours + " dans un tour ; de " + court.ToString("0.00") + " à " + long_.ToString("0.00") + " m (" + ou + "), " + (moyenne / vus).ToString("0.00") + " en moyenne ; au plus près à " + pres.ToString("0.00") + " m du flanc de la bête (" + serre + ")");
            Assert.Greater(vus, 1500); Assert.Greater(tours, 60, "personne ne tourne : rien n'est prouvé"); Assert.Greater(court, 0.12f, "sa main est sur le mors"); Assert.Less(long_, 0.85f, "la longe s'étire"); Assert.Greater(pres, 0.02f, "elle passe au travers de la bête");
        }

        // Arrêtée, elle ne se met devant la porte de personne, et laisse de quoi passer à côté d'elle.
        [Test]
        public void Arretee_elle_ne_barre_ni_porte_ni_rue()
        {
            int arrets = 0; foreach (var c in Elles) foreach (var x in c.journee.Where(x => x.roule == null).GroupBy(x => x.ou.xz).Select(g => g.First()))
            {
                arrets++; foreach (var s in lieux.Seuils) Assert.Greater(Loin(s.Value.pied, x.ou.xz, x.sens), 0.4f, Dite(c) + " barre la porte du lot " + s.Key);
                // À un mètre dix de chaque flanc, de la tête de la bête au cul de la charrette : un passant va d'un bout à l'autre d'un côté au moins.
                float2 g = Attelage.Gauche(x.sens); bool Passe(float cote) { for (float d = -1.5f; d <= 4; d += 0.25f) { bool libre = false; for (float w = 1.35f; w <= 3.2f && !libre; w += 0.2f) libre = lieux.Voies.Libre(x.ou.xz + x.sens * d + g * cote * w); if (!libre) return false; } return true; } Assert.IsTrue(Passe(1) || Passe(-1), Dite(c) + " barre la rue en " + x.ou.xz);
            }
            Assert.GreaterOrEqual(arrets, 6);
        }

        [Test]
        public void La_meme_ville_a_les_memes_charrettes()
        {
            var encore = new PeupleDeLaCite(new Itineraires(lieux), Metiers(), vitesses); CollectionAssert.AreEqual(Elles.Select(c => (c.empreinte, c.meneur.Cle, c.fin)), encore.Charrettes.Select(c => (c.empreinte, c.meneur.Cle, c.fin))); Assert.AreEqual(Elles.Count, Elles.Select(c => c.empreinte).Distinct().Count());
        }

        // Un chantier qui attend sa matière la voit venir en charrette : la pierre du dehors, les planches de la halle.
        [Test]
        public void Un_chantier_recoit_sa_matiere_en_charrette()
        {
            var s = CiteDeMontagneTests.Site(); float2 P(Vector2 v) => new float2(v.x, v.y); float Large(LotDuSite l) { float w = 1; while (w < 9 && lieux.Voies.Libre(P(l.A + l.B) / 2 - P(l.VersLeFond) * w)) w += 0.25f; return w; } var libres = s.Lots.Where(l => !lieux.Seuils.ContainsKey(l.Rang) && l.Largeur > 6 && l.Profondeur > 7 && Large(l) > 3).OrderByDescending(Large).ThenBy(l => l.Rang).ToList(); var chantiers = new List<ChantierVu>();
            // Les tas d'un chantier prennent la rue devant lui : on en retient, loin les uns des autres, là où elle reste assez large pour une charrette, à commencer par les rues les plus larges.
            LieuxDeLaCite Autour(IEnumerable<ChantierVu> eux) => new LieuxDeLaCite(s, kit, poses, rangement.Details, rangement.Postes, eux, sol, null, ScenesDeLaCiteTests.Scenes().Sentiers.Traces, ScenesDeLaCiteTests.Occupes());
            var la = new List<float2>(); foreach (var l in libres) { if (chantiers.Count == 2) break; if (la.Any(q => math.distance(q, P(l.A)) < 110)) continue; var c = OuvriersDeLaCite.Placer(UneMaison(l.Avec("logis", 1, 1), "fondations"), kit, p => sol(p.x, p.y)); c.bras = 6; c.part = 0.5f; c.identifiant = 40 + chantiers.Count; c.attend = new[] { "pierre", "planches" }[chantiers.Count]; c.attendKg = 390; var autour = Autour(chantiers.Append(c)); new Itineraires(autour); if (chantiers.Append(c).All(x => autour.Quais(x.tas.Concat(x.libres).Where(h => !h.dedans && !h.echelle).ToList(), 22).Count > 1)) { chantiers.Add(c); la.Add(P(l.A)); } }
            Assert.AreEqual(2, chantiers.Count, "aucun chantier ne se sert"); var places = Autour(chantiers); var ville = new PeupleDeLaCite(new Itineraires(places), Metiers(), vitesses); var servis = ville.Charrettes.Where(c => c.portees.Any(x => x.chantier != null && !x.sort)).ToList();
            Debug.Log("CHANTIERS SERVIS : " + string.Join(" ; ", servis.Select(c => string.Join(", ", c.portees.Select(x => (x.sort ? "prend " : "laisse ") + x.charges + " " + x.quoi + (x.chantier == null ? "" : " du chantier " + x.chantier.identifiant)))))); CollectionAssert.AreEquivalent(new[] { "pierre", "planches" }, servis.Select(c => c.portees.Last().quoi).Distinct(), "un chantier attend encore");
            foreach (var c in servis) { var x = c.portees.Last(); Assert.AreEqual(x.chantier.attend, x.quoi); Assert.LessOrEqual(x.charges * PeupleDeLaCite.CHARGE_KG, x.chantier.attendKg + PeupleDeLaCite.CHARGE_KG); Assert.AreEqual(x.quoi == "planches", c.portees.Count == 2 && c.portees[0].sort, "d'où vient-elle ?"); var fin = c.journee.Last(j => j.roule == null).ou.xz; Assert.Less(x.chantier.tas.Concat(x.chantier.libres).Min(h => math.distance(h.ou.xz, fin)), 20, "elle s'arrête loin du chantier"); }
            Assert.IsEmpty(Touches(Balayage.De(ville.Charrettes), out _).Take(6)); var fautes = new List<string>(); Dessous(ville.Charrettes, ville.Gens, fautes); Assert.IsEmpty(fautes.Take(6)); foreach (var c in chantiers) c.attend = null; Assert.IsFalse(new PeupleDeLaCite(new Itineraires(places), Metiers(), vitesses).Charrettes.Any(c => c.portees.Any(x => x.chantier != null)), "on livre un chantier qui n'attend rien");
        }

        // Ce qu'un chantier attend se lit du monde : la matière qu'on y apporte en ce moment, moins ce qui en est arrivé. Rien quand on y monte ce qu'on a, ni quand personne n'y vient.
        [Test]
        public void Un_chantier_n_attend_que_ce_que_le_monde_fait_porter()
        {
            ChantierLu C(string travail, long bras = 6, string arret = null) => new ChantierLu { Travail = travail, Bras = bras, Arret = arret, BoisKg = 900, BoisLivreKg = 850, PlanchesKg = 400, PlanchesLivreesKg = 100, PierreKg = 5000, PierreLivreeKg = 1000 };
            Assert.AreEqual(("bois", 50d), CiteDeMontagne.Attendu(C("bois"))); Assert.AreEqual(("planches", 300d), CiteDeMontagne.Attendu(C("planches"))); Assert.AreEqual(("pierre", 4000d), CiteDeMontagne.Attendu(C("pierre"))); foreach (var c in new[] { C("pose"), C(null), C("bois", 0), C("bois", 6, "faim") }) Assert.IsNull(CiteDeMontagne.Attendu(c).quoi);
        }

        // ---------- Le joueur et elle ----------

        // À l'arrêt, elle est un mur : on en reste dehors, du côté le plus proche où rien ne nous retient ; hors de sa place, rien ne nous bouge.
        [Test]
        public void Une_charrette_ecarte_le_promeneur_sans_le_mettre_dans_un_mur()
        {
            var e = Attelage.Emprise(new float2(100, 50), math.normalize(new float2(2, 1))); var places = Enumerable.Repeat(e, PromeneurDeMontagne.MOMENTS).ToArray(); Vector2 P(float devant, float gauche) { float2 p = e.Ou(devant, gauche); return new Vector2(p.x, p.y); } int pousses = 0; foreach (float x in new[] { -1f, 0.4f, 2f, 3.6f }) foreach (float y in new[] { -0.9f, -0.2f, 0.3f, 1f })
            {
                var libre = PromeneurDeMontagne.Ecarter(places, P(x, y), 0.03f, _ => false); Assert.Greater(e.Distance(libre), 0.3f, "on reste dessous"); Assert.Less(Vector2.Distance(libre, P(x, y)), 1.6f, "on est jeté au loin"); float2 q = e.Vers(libre);
                var mur = PromeneurDeMontagne.Ecarter(places, P(x, y), 0.03f, p => math.distance(p, libre) < 0.01f); Assert.Greater(e.Distance(mur), 0.3f); Assert.Greater(Vector2.Distance(mur, libre), 0.3f, "poussé dans le mur"); pousses++;
            }
            Assert.AreEqual(16, pousses); foreach (var p in new[] { P(-2, 0), P(1, 1.6f), P(1, -1.6f), P(4.4f, 0) }) Assert.AreEqual(p, PromeneurDeMontagne.Ecarter(places, p, 0.03f, _ => false)); Assert.AreEqual(P(1, 0), PromeneurDeMontagne.Ecarter(places, P(1, 0), 0.03f, _ => true), "sans issue, on ne bouge pas");
        }

        // Quand elle vient sur nous, on lui laisse la place d'un pas de côté, au pas d'un homme et avant qu'elle nous touche : elle ne nous
        // emmène pas devant elle. Entre deux murs, on recule jusqu'où il y a de la place.
        [Test]
        public void Devant_une_charrette_qui_vient_on_fait_un_pas_de_cote()
        {
            const float ALLURE = 1.25f, LA = 12, BORD = Attelage.DEMI - 0.15f + 0.35f; var route = Attelage.Emprise(new float2(100, 50), math.normalize(new float2(2, 1))); int passages = 0;
            // On se tient `LA` mètres devant elle, `y` à sa gauche, sans marcher ; elle passe. De combien elle nous emmène, à quelle distance de sa route on finit, notre pas le plus vif, et de combien elle nous frôle.
            (float emmene, float cote, float vite, float frole) Passer(float y, float images, Func<float, float, bool> mur)
            {
                Vector2 ou = route.Ou(LA, y); float vite = 0, frole = 9; bool Bute(Vector2 p) { float2 q = route.Vers(p); return mur(q.x, q.y); }
                for (float s = 0; s < 30; s += ALLURE / images) { var places = Enumerable.Range(0, PromeneurDeMontagne.MOMENTS).Select(n => Attelage.Emprise(route.Ou(s + n * Charrette.MOMENT * ALLURE, 0), route.sens, -0.15f)).ToArray(); var ici = PromeneurDeMontagne.Ecarter(places, ou, PromeneurDeMontagne.PAS / images, Bute); vite = math.max(vite, Vector2.Distance(ici, ou) * images); ou = ici; frole = math.min(frole, places[0].Distance(ou)); Assert.IsFalse(Bute(ou), "poussé dans le mur"); }
                passages++; float2 fin = route.Vers(ou); return (fin.x - LA, fin.y, vite, frole);
            }
            foreach (float images in new[] { 20f, 60f, 144f }) foreach (float y in new[] { -1.1f, -0.6f, 0.05f, 0.4f, 1f })
            {
                float pres = math.sign(y); var libre = Passer(y, images, (x, z) => false); Assert.AreEqual(0, libre.emmene, 0.05f, "elle nous emmène"); Assert.AreEqual(pres * BORD, libre.cote, 0.02f); Assert.LessOrEqual(libre.vite, PromeneurDeMontagne.PAS + 0.02f, "on est jeté de côté"); Assert.Greater(libre.frole, 0.33f, "elle nous passe dessus");
                var mur = Passer(y, images, (x, z) => z * pres > 1.2f); Assert.AreEqual(0, mur.emmene, 0.05f); Assert.AreEqual(-pres * BORD, mur.cote, 0.02f, "de l'autre côté, il y a de la place"); Assert.LessOrEqual(mur.vite, PromeneurDeMontagne.PAS + 0.02f); Assert.Greater(mur.frole, 0.33f);
                var passage = Passer(y, images, (x, z) => x < 20 && math.abs(z) > 1.2f); Assert.AreEqual(8.5f, passage.emmene, 1, "au bout du passage, on s'écarte"); Assert.AreEqual(BORD, math.abs(passage.cote), 0.02f); Assert.Greater(passage.frole, 0.33f);
            }
            Assert.AreEqual(45, passages);
        }

        // Sur ses vraies routes, virages, portes et passages compris : où qu'on l'attende sur son chemin, sans bouger, elle nous laisse à deux pas de
        // là ; dans le cercle où elle fait demi-tour, on recule jusqu'au milieu.
        [Test]
        public void Nulle_part_en_ville_une_charrette_ne_nous_emmene()
        {
            const float IMAGE = 1 / 30f, EPAULE = 0.35f; var murs = Murs(poses); var attentes = new ConcurrentBag<(float emmene, float vite, float frole, string ou)>();
            bool Bute(Vector2 v)
            {
                float2 p = v; int2 c0 = (int2)math.floor((p - EPAULE) / 8), c1 = (int2)math.floor((p + EPAULE) / 8); for (int y = c0.y; y <= c1.y; y++) for (int x = c0.x; x <= c1.x; x++) if (murs.TryGetValue(new int2(x, y), out var l)) foreach (var (m, _) in l) { float2 q = m.Vers(p); if (q.x > m.bornes.x - EPAULE && q.x < m.bornes.z + EPAULE && q.y > m.bornes.y - EPAULE && q.y < m.bornes.w + EPAULE) return true; } return false;
            }
            Parallel.ForEach(Elles, c =>
            {
                for (int e = 0; e < c.journee.Length; e++) for (float t0 = 8; c.journee[e].roule != null && t0 < c.journee[e].roule.Duree - 4; t0 += 5) foreach (float y in new[] { -0.7f, 0, 0.7f })
                {
                    int k = e; float debut = c.journee[e].debut; var la = c.Voir(debut + t0, ref k); Vector2 ici = la.ou.xz + Attelage.Gauche(la.sens) * y, depart = ici; if (Bute(ici)) continue; float vite = 0, frole = 9; var places = new Emprise[PromeneurDeMontagne.MOMENTS];
                    for (float t = t0 - 7; t < t0 + 6; t += IMAGE) { c.Tenir(debut + t, k, places); var va = PromeneurDeMontagne.Ecarter(places, ici, PromeneurDeMontagne.PAS * IMAGE, Bute); vite = math.max(vite, Vector2.Distance(va, ici) / IMAGE); ici = va; frole = math.min(frole, places[0].Distance(ici)); }
                    attentes.Add((Vector2.Distance(ici, depart), vite, frole, Dite(c) + " en " + la.ou.xz + ", " + y + " à gauche"));
                }
            });
            var loin = attentes.OrderByDescending(a => a.emmene).ThenBy(a => a.ou, StringComparer.Ordinal).ToList(); float vif = attentes.Max(a => a.vite), pres = attentes.Min(a => a.frole); Debug.Log("PROMENEUR : " + loin.Count + " attentes ; écarté de " + loin[0].emmene.ToString("0.0") + " m au plus (" + loin[0].ou + "), de plus de 1,6 m " + loin.Count(a => a.emmene > 1.6f) + " fois ; " + vif.ToString("0.0") + " m/s au plus ; frôlé à " + pres.ToString("0.00") + " m");
            Assert.Greater(loin.Count, 2000, "pas assez d'attentes pour juger"); Assert.Less(loin[0].emmene, 4.5f, loin[0].ou + " nous emmène"); Assert.Less(vif, 3, "on est jeté de côté"); Assert.Greater(pres, 0.3f, "elle nous passe dessus");
        }

        // Ni le vent ni la saison ne prennent à ce qui roule : une bâche ou un feuillage du décor s'agite, une charge est sanglée.
        [Test]
        public void Rien_d_elle_ne_s_agite_au_vent()
        {
            int couleurs = kit.Matieres.Indice("couleurs"), points = 0, pieces = kit.tranches.Length / KitDeMontagne.NIVEAUX, siennes = 0; for (int r = 0; r < pieces; r++)
            {
                string nom = kit.Piece(r).nom; if (!nom.StartsWith("attelage_", StringComparison.Ordinal)) continue; siennes++; for (int k = 0; k < KitDeMontagne.NIVEAUX; k++) { var t = kit.Lire(r, k); for (int v = t.sommet; v < t.sommet + t.sommets; v++) if (kit.couches[v] == couleurs) { points++; Assert.AreEqual(0, kit.etats[v].a, nom + " flotte"); Assert.Greater(math.abs(kit.etats[v].b / 255f - 0.9f), 0.02f, nom + " tombe à l'automne"); } }
            }
            Assert.GreaterOrEqual(siennes, 10); Assert.Greater(points, 100);
        }

        // ---------- Sa bête ----------

        // La peau du cheval, telle que ses os la portent à cet instant, dans la ville.
        static void Vetir(float3[] peau, Os[] os, float3 ou, float2 sens, float3[] ici)
        {
            float2 g = Attelage.Gauche(sens); for (int v = 0; v < peau.Length; v++) { PasDuCheval.Porter(peau[v], out int a, out int b, out float part); float3 p = Porte(os[a], a, peau[v]); if (part > 0) p = math.lerp(p, Porte(os[b], b, peau[v]), part); float2 q = ou.xz + g * p.x - sens * p.z; ici[v] = new float3(q.x, ou.y + p.y, q.y); }
        }
        static float3 Porte(Os o, int k, float3 v) => o.ou + math.mul(o.tourne, v - PasDuCheval.Repos(k));
        static float3[] Peau() { var q = kit.tranches[kit.Rang("attelage_cheval_0") * KitDeMontagne.NIVEAUX]; var p = new float3[q.sommets]; for (int v = 0; v < p.Length; v++) p[v] = kit.positions[q.sommet + v]; return p; }

        // Les jointures que plie le jeu sont celles que Blender a sculptées ; à l'arrêt, chaque point de la peau est à sa place, sauf l'encolure
        // qu'elle baisse et la queue.
        [Test]
        public void Les_jointures_du_cheval_sont_dans_sa_peau()
        {
            var peau = Peau(); Assert.Greater(peau.Length, 3000); for (int patte = 0; patte < 4; patte++) for (int k = 1; k < 3; k++)
            {
                float3 j = PasDuCheval.Repos(PasDuCheval.PATTES + patte * 3 + k); var autour = peau.Where(v => math.abs(v.y - j.y) < 0.035f && math.distance(v.xz, j.xz) < 0.16f).ToList(); Assert.Greater(autour.Count, 6, "pas de peau à la jointure " + patte + "/" + k); float2 bas = new float2(autour.Min(v => v.x), autour.Min(v => v.z)), haut = new float2(autour.Max(v => v.x), autour.Max(v => v.z)); Assert.Less(math.distance((bas + haut) / 2, j.xz), 0.035f, "la jointure " + patte + "/" + k + " est hors de la patte"); Assert.Less(math.cmax(haut - bas), 0.24f);
            }
            // Le ventre et la sangle, entre les pattes, ne suivent aucune d'elles.
            foreach (var v in peau.Where(v => math.abs(v.z) < 0.15f && v.y > 0.72f)) { PasDuCheval.Porter(v, out int a, out int b, out float part); Assert.IsTrue(a == PasDuCheval.TRONC && (b == PasDuCheval.TRONC || part < 0.15f), "le ventre suit une patte en " + v); }
            var os = new Os[PasDuCheval.OS]; PasDuCheval.Poser(null, 0, 0, 3, Assise.De(new float2(10, 20), new float2(0, 1), _ => 5), new float2(0, 1), _ => 5, os); var ici = new float3[peau.Length]; Vetir(peau, os, new float3(10, 5, 20), new float2(0, 1), ici); for (int v = 0; v < peau.Length; v++) if (peau[v].z < 0.7f && (peau[v].z > -0.42f || peau[v].y < 0.7f)) Assert.Less(math.distance(ici[v], new float3(10 - peau[v].x, 5 + peau[v].y, 20 - peau[v].z)), 0.035f, "la bête arrêtée se déforme en " + peau[v]);
        }

        // Elle marche : un sabot posé ne glisse ni ne s'enfonce tant qu'il porte, deux au moins portent toujours, et sa peau ne se déchire pas.
        [Test]
        public void Un_sabot_pose_ne_glisse_pas()
        {
            const float DT = 0.04f; var peau = Peau(); var ici = new float3[peau.Length]; var avant = new float3[peau.Length]; var os = new Os[PasDuCheval.OS]; Func<float2, float> altitude = lieux.Altitude;
            var soles = Enumerable.Range(0, 4).Select(k => { float3 j = PasDuCheval.Repos(PasDuCheval.PATTES + k * 3); return Enumerable.Range(0, peau.Length).Where(v => peau[v].y < 0.03f && peau[v].x * j.x > 0 && peau[v].z * j.z > 0).ToArray(); }).ToArray(); foreach (var s in soles) Assert.Greater(s.Length, 5, "un sabot sans sole");
            var bords = new HashSet<(int, int)>(); var q = kit.tranches[kit.Rang("attelage_cheval_0") * KitDeMontagne.NIVEAUX]; for (int t = 0; t < q.indices; t += 3) for (int n = 0; n < 3; n++) { int a = kit.indices[q.triangle + t + n], b = kit.indices[q.triangle + t + (n + 1) % 3]; bords.Add((math.min(a, b), math.max(a, b))); }
            int vus = 0, appuis = 0, peu = 4; float glisse = 0, sous = 0, haut = 0, tire = 0, patte = 0; string ou = null, enfonce = null, etire = null; float Courbe(Roulage r, float f) { r.Bete(f - 0.1f, out var u); r.Bete(f + 0.1f, out var v); return math.acos(math.min(1, math.dot(u, v))) / (0.2f * r.Longueur / r.foulees[r.foulees.Length - 1]); }
            foreach (var c in Elles.Take(4)) for (int e = 0; e < c.journee.Length; e++)
            {
                // Quelques secondes de chaque trajet, image après image, à plusieurs endroits.
                var r = c.journee[e].roule; if (r == null) continue; for (float de = 0.2f; de < r.Duree - 1; de += math.max(4, r.Duree / 9))
                {
                    var portait = new bool[4]; for (int pas = 0; pas < 45 && de + pas * DT < r.Duree; pas++)
                    {
                        float t = c.journee[e].debut + de + pas * DT; int k = e; var a = c.Voir(t, ref k); var assise = Assise.De(a.ou.xz + a.sens * Attelage.TIMON, a.sens, altitude); PasDuCheval.Poser(r, a.foulee, a.allure, t, assise, a.sens, altitude, os); Vetir(peau, os, assise.ou, a.sens, ici); vus++; int portent = 0;
                        for (int p = 0; p < 4; p++)
                        {
                            int lui = soles[p].OrderBy(v => ici[v].y - altitude(ici[v].xz)).First(); float bas = ici[lui].y - altitude(ici[lui].xz); if (-bas > sous) { sous = -bas; enfonce = "patte " + p + " à " + t.ToString("0.00") + " s, " + a.allure.ToString("0.00") + " m/s, tourne de " + math.degrees(Courbe(r, a.foulee)).ToString("0") + "° par mètre"; } bool porte = PasDuCheval.Porte(r, a.foulee, p, out _); if (porte) portent++; if (porte && bas > haut) haut = bas;
                            if (porte && portait[p]) { appuis++; float d = math.distance(ici[lui].xz, avant[lui].xz); if (d > glisse) { glisse = d; ou = "patte " + p + " à " + t.ToString("0.00") + " s, " + a.allure.ToString("0.00") + " m/s, tourne de " + math.degrees(Courbe(r, a.foulee)).ToString("0") + "° par mètre"; } } portait[p] = porte;
                        }
                        peu = math.min(peu, portent); if (pas % 3 == 0) foreach (var (m, n) in bords) { float d = math.distance(ici[m], ici[n]) - math.distance(peau[m], peau[n]); if (peau[m].y < 0.6f && peau[n].y < 0.6f) patte = math.max(patte, d); if (d > tire) { tire = d; etire = peau[m] + " à " + t.ToString("0.00") + " s, " + a.allure.ToString("0.00") + " m/s, tourne de " + math.degrees(Courbe(r, a.foulee)).ToString("0") + "° par mètre"; } } (ici, avant) = (avant, ici);
                    }
                }
            }
            Debug.Log("SABOTS : " + vus + " images, " + appuis + " appuis ; glisse au pire de " + (glisse * 1000).ToString("0.0") + " mm d'une image à l'autre (" + ou + "), s'enfonce de " + (sous * 100).ToString("0.0") + " cm (" + enfonce + "), se pose à " + (haut * 100).ToString("0.0") + " cm du sol, porte sur " + peu + " pieds au moins ; la peau s'étire de " + (tire * 100).ToString("0.0") + " cm (" + etire + "), et de " + (patte * 100).ToString("0.0") + " cm au plus sous le genou");
            // Entre ses cuisses et sous l'aisselle, qu'on ne voit pas, un pli s'ouvre d'une vingtaine de centimètres ; un point oublié par son os s'en écarterait du double.
            Assert.Greater(appuis, vus * 1.5f, "elle ne pose pas les pieds"); Assert.Less(glisse, 0.012f, "un sabot glisse"); Assert.Less(sous, 0.03f, "un sabot s'enfonce"); Assert.Less(haut, 0.02f, "un sabot se pose en l'air"); Assert.GreaterOrEqual(peu, 2, "elle saute"); Assert.Less(tire, 0.26f, "la peau se déchire"); Assert.Less(patte, 0.09f, "une patte se déchire");
        }
    }
}
