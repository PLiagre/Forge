using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Forge.Interface;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // Les chantiers de la cité : une maison se démonte sans rien perdre et se remonte sans que rien ne flotte, un échafaudage suit son
    // mur et le sol, un sol retouché vaut un sol refait, la hache suit l'ordre du monde, et le feuillet dit ce que le monde sert.
    public sealed class ChantiersTests
    {
        const string RACINE = "Assets/ForgeLocal3D/Montagne/", PONT = "Assets/ForgeLocal3D/Pont/Tests/"; const float T = KitDeMontagne.TRAVEE;
        static KitCharge Kit() => new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>(RACINE + "Reglages/Kit.asset"));
        static float2 P(Vector2 v) => new float2(v.x, v.y);

        // Toutes les façons de bâtir une maison : niveau, usage, étages, sens du toit, voisines.
        static IEnumerable<FicheDeMaison> Fiches()
        {
            for (int niveau = 1; niveau <= 3; niveau++)
                foreach (UsageDeMaison usage in Enum.GetValues(typeof(UsageDeMaison)))
                    for (int etages = 0; etages <= 2; etages++)
                        foreach (bool pignon in new[] { true, false })
                            for (uint g = 1; g <= 4; g++)
                                yield return new FicheDeMaison { graine = g * 131 + (uint)niveau, niveau = niveau, usage = usage, etages = etages, largeur = 4.6f + g * 1.1f, profondeur = 8 + g, pignonSurRue = pignon, sol = new float4(-0.2f, -0.6f, 0.3f, -1.1f) };
        }

        // ---------- Une maison qui monte ----------

        [Test]
        public void Une_maison_se_demonte_sans_rien_perdre_ni_rien_doubler()
        {
            using (var kit = Kit())
            {
                string[] duChantier = { "ferme_", "pannes_", "portique_", "solivage_" }, dehors = { "glacons_", "enseigne", "torche" }; int maisons = 0;
                foreach (var f in Fiches())
                {
                    var m = CompositionDeMaison.Composer(kit, f); var (ossature, pans, murs, couverture) = CompositionDeMaison.Demonter(kit, f, m); maisons++;
                    string Nom(Pose p) => kit.Piece(p.piece).nom; bool Commence(string nom, string[] mots) => mots.Any(x => nom.StartsWith(x, StringComparison.Ordinal)); string Dire(Pose p) => Nom(p) + p.ou + p.angle + p.echelle;
                    var attendues = m.poses.Where(p => p.recul < 2 && !Commence(Nom(p), dehors)).Select(Dire).OrderBy(x => x, StringComparer.Ordinal).ToArray(); var rendues = new[] { ossature, pans, murs, couverture }.SelectMany(x => x.poses).Where(p => !Commence(Nom(p), duChantier)).Select(Dire).OrderBy(x => x, StringComparer.Ordinal).ToArray();
                    CollectionAssert.AreEqual(attendues, rendues, "niveau " + f.niveau + ", " + f.etages + " étages, " + f.usage);
                    Assert.IsTrue(couverture.poses.All(p => Commence(Nom(p), new[] { "toit_", "lucarne_", "cheminee_", "tourelle_toit_" })) && couverture.poses.Count > 2); Assert.IsFalse(murs.poses.Any(p => Nom(p).Contains("colombage") || Nom(p).Contains("torchis")), "un pan de bois parmi les murs");
                    foreach (var part in new[] { ossature, pans, murs, couverture }) { Assert.AreSame(m.teintes, part.teintes); Assert.AreEqual(m.emprise, part.emprise); Assert.AreEqual(m.gauchissement.creux, part.gauchissement.creux); }
                }
                Assert.AreEqual(3 * 3 * 3 * 2 * 4, maisons);
            }
        }

        // Quand la charpente se lève, les murs ne sont pas encore là : chaque ferme a ses deux pieds sur des poteaux, étage après étage,
        // jusqu'au sol.
        [Test]
        public void Aucune_ferme_ne_flotte()
        {
            using (var kit = Kit())
            {
                int pieds = 0, croupes = 0;
                foreach (var f in Fiches())
                {
                    var m = CompositionDeMaison.Composer(kit, f); var ossature = CompositionDeMaison.Demonter(kit, f, m).ossature; string Nom(Pose p) => kit.Piece(p.piece).nom; var poteaux = new List<float3>(); float3 Le(Pose p, float x) => p.ou + new float3(math.cos(p.angle), 0, -math.sin(p.angle)) * (x * p.echelle.x);
                    foreach (var p in ossature.poses) if (Nom(p).Contains("poteau")) poteaux.Add(p.ou); else if (Nom(p).StartsWith("portique_")) { float l = kit.Piece(p.piece).travees * T; poteaux.Add(Le(p, 0.34f)); poteaux.Add(Le(p, l - 0.34f)); }
                    var fermes = ossature.poses.Where(p => Nom(p).StartsWith("ferme_")).ToArray(); int rangs = math.max(2, (int)math.round((f.pignonSurRue ? f.profondeur : f.largeur) / T)); int droites = rangs - math.csum(m.rabats); Assert.Greater(droites, 0); Assert.AreEqual(droites + 1, fermes.Length, "une ferme par travée, sauf sous un toit rabattu"); Assert.AreEqual(droites, ossature.poses.Count(p => Nom(p).StartsWith("pannes_"))); if (droites < rangs) croupes++;
                    for (int e = 0; e <= f.etages; e++)
                    {
                        float y = e == 0 ? 0 : KitDeMontagne.RDC + KitDeMontagne.PLANCHER + (e - 1) * (KitDeMontagne.ETAGE + KitDeMontagne.PLANCHER);
                        foreach (var ferme in fermes)
                            foreach (float x in new[] { 0.2f, kit.Piece(ferme.piece).travees * T - 0.2f })
                            {
                                float3 pied = Le(ferme, x); Assert.AreEqual(m.hauteurDuMur, ferme.ou.y, 1e-3f); pieds++;
                                // Au-dessus d'une échoppe ou d'une étable, le linteau la porte, d'un poteau à l'autre.
                                int pres = poteaux.Count(q => math.abs(q.y - y) < 0.05f && math.distance(q.xz, pied.xz) < 1.05f), autour = poteaux.Count(q => math.abs(q.y - y) < 0.05f && math.distance(q.xz, pied.xz) < 1.75f); Assert.IsTrue(pres > 0 || autour > 1, "niveau " + f.niveau + ", étage " + e + (f.pignonSurRue ? ", pignon" : ", égout") + " sur rue : rien sous la ferme en " + pied);
                            }
                    }
                }
                Assert.Greater(pieds, 2000); Assert.Greater(croupes, 20, "aucun toit rabattu");
            }
        }

        // La façade d'une maison ne tient qu'à elle : une voisine qui vient, s'en va ou se rebâtit n'y change rien.
        [Test]
        public void Une_voisine_ne_change_pas_la_facade()
        {
            using (var kit = Kit())
                foreach (var f in Fiches())
                {
                    string Facade(FicheDeMaison g) => string.Join(";", CompositionDeMaison.Composer(kit, g).poses.Where(p => p.angle == 0 && p.recul == 0 && (kit.Piece(p.piece).nom.StartsWith("rdc_") || kit.Piece(p.piece).nom.StartsWith("etage_"))).Select(p => kit.Piece(p.piece).nom + p.ou + p.echelle));
                    FicheDeMaison Avec(float gauche, float droite, bool nue) => new FicheDeMaison { graine = f.graine, niveau = f.niveau, usage = f.usage, etages = f.etages, largeur = f.largeur, profondeur = f.profondeur, pignonSurRue = f.pignonSurRue, sol = f.sol, voisinGauche = gauche, voisinDroit = droite, nuGauche = nue && gauche > 0, nuDroit = nue && droite > 0 };
                    string seule = Facade(f); Assert.Greater(seule.Length, 100); foreach (var (g, d, nue) in new[] { (3f, 0f, false), (0f, 6f, false), (6f, 9f, false), (6f, 9f, true), (0f, 6f, true) }) Assert.AreEqual(seule, Facade(Avec(g, d, nue)), "voisines " + g + " et " + d + (nue ? ", à terre" : ""));
                }
        }

        [Test]
        public void Un_mur_mitoyen_parait_aveugle_quand_la_voisine_tombe()
        {
            using (var kit = Kit())
            {
                int vus = 0;
                foreach (var f in Fiches())
                {
                    f.voisinGauche = CompositionDeMaison.HauteurDuMur(f.etages); string Nom(Pose p) => kit.Piece(p.piece).nom; int[] Mur(bool nue, bool fenetres) { f.nuGauche = nue; return CompositionDeMaison.Composer(kit, f).poses.Where(p => math.abs(p.angle - math.PI / 2) < 1e-3f && math.abs(p.ou.x) < 0.05f && p.recul < 2 && !Nom(p).StartsWith("toit_") && !Nom(p).StartsWith("pignon_") && (!fenetres || Nom(p).Contains("fenetre") || Nom(p).Contains("meneaux"))).Select(p => p.piece).ToArray(); }
                    int cache = Mur(false, false).Length, nu = Mur(true, false).Length, travees = (int)math.round(f.profondeur / T); Assert.GreaterOrEqual(nu - cache, travees * (f.etages + 1), "niveau " + f.niveau + " : un trou à la place du mur mitoyen"); Assert.AreEqual(0, Mur(true, true).Length, "une fenêtre donne chez la voisine"); vus++;
                    var tout = CompositionDeMaison.Composer(kit, f); Assert.IsFalse(tout.poses.Any(p => Nom(p) == "escalier_bois" && p.ou.x < 0), "un escalier sur la parcelle voisine");
                }
                Assert.Greater(vus, 100);
            }
        }

        // ---------- L'échafaudage ----------

        [Test]
        public void Un_echafaudage_suit_son_mur_descend_au_sol_et_contourne_ce_qui_gene()
        {
            using (var kit = Kit())
                foreach (float angle in new[] { 0f, math.PI / 2, 2.1f })
                {
                    const float LONG = 13.4f; var o = new float3(3, 0, -2); var le = new float3(math.cos(angle), 0, -math.sin(angle)); var dehors = new float3(-math.sin(angle), 0, -math.cos(angle)); float Haut(float d) => 6 + math.floor(d / 4) * 0.5f; float Sol(float3 q) => 0.15f * math.dot(q - o, le) - 0.8f; bool Gene(float3 q) { float d = math.dot(q - o, le); Assert.Greater(math.dot(q - o, dehors), 0.3f, "on demande ce qui gêne derrière le mur"); return d > 5.8f && d < 7.6f; }
                    var c = new Ouvrages.Composeur(kit, 5); Ouvrages.Echafauder(c, o, angle, LONG, Haut, Sol, Gene); string Nom(Pose p) => kit.Piece(p.piece).nom; var travees = c.m.poses.Where(p => Nom(p) != "echafaudage_bout").ToArray(); int n = (int)math.round(LONG / T); float s = LONG / (n * T); int debout = 0;
                    for (int k = 0; k < n; k++)
                    {
                        float a = k * T * s, milieu = a + T * s / 2; var ici = travees.Where(p => math.abs(math.dot(p.ou - o, le) - a) < 0.01f).OrderBy(p => p.ou.y).ToArray(); if (milieu > 5.8f && milieu < 7.6f) { Assert.AreEqual(0, ici.Length, "un échafaudage dans ce qui gêne"); continue; }
                        debout++; Assert.Greater(ici.Length, 2); Assert.AreEqual(Haut(milieu), ici.Last().ou.y + Ouvrages.LEVEE, 1e-3f, "le dernier plancher est au haut du mur"); for (int e = 1; e < ici.Length; e++) Assert.AreEqual(Ouvrages.LEVEE, ici[e].ou.y - ici[e - 1].ou.y, 1e-3f);
                        float sol = math.min(Sol(o + le * a + dehors), Sol(o + le * (a + T * s) + dehors)); Assert.Less(ici[0].ou.y, sol + 0.31f, "une perche s'arrête au-dessus du sol"); Assert.Greater(ici[0].ou.y + Ouvrages.LEVEE, sol, "un plancher entier sous terre"); Assert.IsTrue(ici.All(p => p.angle == angle && math.abs(p.echelle.x - s) < 1e-4f));
                    }
                    Assert.Greater(debout, 5); Assert.Greater(c.m.poses.Count(p => Nom(p) == "echafaudage_bout"), 5, "un rang sans perche au bout"); Assert.IsTrue(c.m.poses.All(p => math.abs(math.dot(p.ou - o, dehors)) < 1e-3f), "un pied hors du mur");
                }
        }

        [Test]
        public void Une_tour_ronde_et_une_tour_carree_sont_entourees()
        {
            using (var kit = Kit())
            {
                float r = Ouvrages.RAYON_DE_TOUR; var ronde = new Ouvrages.Composeur(kit, 3); Ouvrages.EchafauderAutour(ronde, new MaisonComposee { emprise = new float4(-r, -r, r, r) }, true, 12, _ => 0, null); var tours = ronde.m.poses.Where(p => p.ou.y > 9).ToArray(); Assert.Greater(tours.Length, 10);
                foreach (var p in ronde.m.poses) { var le = new float2(math.cos(p.angle), -math.sin(p.angle)); float2 milieu = p.ou.xz + le * (T * p.echelle.x / 2), dehors = new float2(-math.sin(p.angle), -math.cos(p.angle)); Assert.AreEqual(r + 0.12f, math.dot(milieu, dehors), 0.02f, "un rang qui mord la tour ou s'en écarte"); Assert.Less(math.distance(milieu, dehors * (r + 0.12f)), 0.02f); }
                // Les perches du dehors se touchent d'un côté au suivant : la couronne n'a pas de trou.
                var angles = tours.Select(p => math.degrees(p.angle)).OrderBy(a => a).ToArray(); for (int i = 1; i < angles.Length; i++) Assert.AreEqual(360f / angles.Length, angles[i] - angles[i - 1], 0.1f); Assert.Greater(tours[0].echelle.x * T * tours.Length, 2 * math.PI * (r + 1.1f));
                var carree = new Ouvrages.Composeur(kit, 3); Ouvrages.EchafauderAutour(carree, new MaisonComposee { emprise = new float4(0, 0, 7.5f, 6) }, false, 9, _ => 0, null); foreach (float a in new[] { 0, -math.PI / 2, math.PI, math.PI / 2 }) Assert.Greater(carree.m.poses.Count(p => p.angle == a), 12, "un côté nu");
                foreach (var p in carree.m.poses) { float2 dehors = new float2(-math.sin(p.angle), -math.cos(p.angle)), q = p.ou.xz + dehors * 0.6f; Assert.IsFalse(q.x > 0.01f && q.x < 7.49f && q.y > 0.01f && q.y < 5.99f, "un rang dans la tour"); }
            }
        }

        // ---------- Le sol et les bois ----------

        static SiteLu Site()
        {
            string donnee = File.ReadAllText(Path.Combine(Path.GetFullPath("../.."), "jeu/data/sites/chambery.json")).TrimEnd(), rangees = string.Join(",", Enumerable.Repeat("\"" + new string('1', 400) + "\"", 400));
            var l = ClientSite.Relire(donnee.Substring(0, donnee.Length - 1) + ",\"terrain\":{\"coin\":[-1000,-1000],\"pas\":5,\"lignes\":[" + rangees + "]},\"premier_jour\":{\"foyers\":2185,\"parties\":[\"village\",\"enceinte\",\"forteresse\"],\"forteresse\":1,\"enceinte\":1,\"a_batir_m2\":1000,\"libre_m2\":600,\"libre_dans_les_murs_m2\":100}}"); Assert.IsTrue(l.Presente, l.Absence); return l.Donnees;
        }

        // Le décor ne refait qu'un coin de son sol : il doit rendre celui qu'on aurait fait d'un seul coup, et ne rien toucher d'autre.
        [Test]
        public void Un_sol_retouche_vaut_un_sol_refait()
        {
            var s = Site(); var batis = s.Lots.Take(300).ToList(); var neuf = s.Lots[640]; var aire = new ReliefDuSite.Aire { coin = new float2(-60, 40), sens = math.normalize(new float2(2, 1)), largeur = 22, fond = 14, passage = 0.8f }; var carreau = new ReliefDuSite.Aire { coin = new float2(200, -330), sens = new float2(1, 0), largeur = 30, fond = 26, passage = 0.7f, entaille = true };
            const int N = ReliefDuSite.COTE; var fait = ReliefDuSite.Faire(s, batis); int Point(float x, float y) => (int)((y - fait.coin.y) / fait.largeur * N) * N + (int)((x - fait.coin.x) / fait.largeur * N); float carriere = fait.hauteurs[Point(215, -317)] - 4; carreau.niveau = carriere; var ensemble = batis.Append(neuf).ToList(); var aires = new[] { aire, carreau }; var refait = ReliefDuSite.Faire(s, ensemble, aires);
            foreach (var (bas, haut) in new[] { (new Vector2(-90, 20), new Vector2(-20, 90)), (new Vector2(185, -345), new Vector2(245, -290)), (Vector2.Min(neuf.A, neuf.B) - Vector2.one * 40, Vector2.Max(neuf.A, neuf.B) + Vector2.one * 40) }) { var zone = ReliefDuSite.Zone(fait, bas, haut); Assert.Greater(zone.width * zone.height, 1000); ReliefDuSite.Retoucher(ref fait, s, ensemble, aires, zone); }
            CollectionAssert.AreEqual(refait.hauteurs, fait.hauteurs); int ecarts = 0; for (int i = 0; i < fait.masques.Length; i++) if (!fait.masques[i].Equals(refait.masques[i]) || !fait.cultures[i].Equals(refait.cultures[i])) ecarts++; Assert.AreEqual(0, ecarts, "points où le sol retouché n'est pas le sol refait");
            float2 dans = aire.coin + aire.sens * 11 + new float2(-aire.sens.y, aire.sens.x) * 7;
            Assert.Greater((float)fait.masques[Point(dans.x, dans.y)].x, 0.5f, "le chantier n'est pas foulé"); Assert.AreEqual(carriere, fait.hauteurs[Point(215, -317)], 0.3f, "la carrière n'est pas taillée");
        }

        // La hache suit l'ordre du monde : la futaie la plus proche de la place d'abord, et tout le bois que le monde compte.
        [Test]
        public void La_futaie_du_decor_est_celle_du_monde()
        {
            var s = Site(); var futaie = CiteDeMontagne.Futaie(s); Assert.Greater(futaie.Count, 3000); double loin = 0, cumul = 0;
            foreach (var (i, j, c) in futaie) { double x = s.Coin.x + (i + 0.5) * s.PasDuCouvert, y = s.Coin.y + (j + 0.5) * s.PasDuCouvert; Assert.GreaterOrEqual(x * x + y * y, loin); loin = x * x + y * y; int densite = s.Couvert[j][i] - '0'; Assert.GreaterOrEqual(densite, s.BoisDes); Assert.AreEqual(densite * s.PasDuCouvert * s.PasDuCouvert / 9.0, c - cumul, 1e-6); cumul = c; }
            Assert.AreEqual(s.Couvert.Sum(l => l.Count(c => c - '0' >= s.BoisDes)), futaie.Count); var servie = LecteurJson.LireObjet(File.ReadAllText(PONT + "cite-chambery.json")); double parM2 = (double)servie["bois_coupe_kg"] / (double)servie["coupe_m2"]; Assert.AreEqual(((double)servie["bois_sur_pied_kg"] + (double)servie["bois_coupe_kg"]) / parM2, cumul, 1, "le bois du monde n'est pas celui du décor");
        }

        [Test]
        public void Un_arbre_abattu_tombe_et_se_releve()
        {
            // Sans `Preparer` : hors du jeu, personne ne désabonnerait cette forêt du rendu, et elle se dessinerait dans les images d'autres essais.
            const BindingFlags CACHE = BindingFlags.Instance | BindingFlags.NonPublic; var go = new GameObject("Forêt d'épreuve"); var foret = go.AddComponent<Foret>(); typeof(Foret).GetField("modeles", CACHE).SetValue(foret, AssetDatabase.LoadAssetAtPath<ReglagesDeMontagne>(RACINE + "Reglages/Reglages.asset").arbres);
            try
            {
                var plants = new List<Plant>(); var r = new Unity.Mathematics.Random(5); for (int i = 0; i < 900; i++) plants.Add(new Plant { ou = new float3(r.NextFloat(-290, 290), 0, r.NextFloat(-40, 40)), taille = r.NextFloat(0.7f, 1.2f), hasard = r.NextFloat(), essence = 0 }); foret.Planter(plants);
                Assert.AreEqual(0, foret.Tombes); int voulus = plants.Count(p => p.ou.x < -120 && p.hasard < 0.5f); Assert.Greater(voulus, 60); int regardes = 0; bool Coupe(float2 p, float tirage) { regardes++; return p.x < -120 && tirage < 0.5f; }
                foret.Couper((bas, haut) => bas.x < -120, Coupe); Assert.AreEqual(voulus, foret.Tombes); Assert.Less(regardes, 700, "toute la forêt a été regardée"); foret.Couper((bas, haut) => bas.x < -120, Coupe); Assert.AreEqual(voulus, foret.Tombes, "un arbre ne tombe pas deux fois");
                // Plus rien ne tombe nulle part : ce qui était à terre se relève quand même.
                foret.Couper((bas, haut) => false, (p, tirage) => false); Assert.AreEqual(0, foret.Tombes);
            }
            finally { typeof(Foret).GetMethod("Arracher", CACHE).Invoke(foret, null); UnityEngine.Object.DestroyImmediate(go); }
        }

        // L'enceinte agrandie : ses pans neufs, et eux seuls, s'ajoutent à ceux qui restent.
        [Test]
        public void Les_pans_neufs_de_l_enceinte_ferment_son_contour()
        {
            var s = Site(); var neufs = CiteDeMontagne.PansNeufs(s, 2).ToList(); var vieux = s.Enceintes[0].Contour; var c = s.Enceintes[1].Contour; Assert.Greater(neufs.Sum(p => math.distance(p.a, p.b)), 700); Assert.AreEqual(vieux.Length - 1, CiteDeMontagne.PansNeufs(s, 1).Count(), "la première enceinte est neuve en entier");
            bool Vieux(Vector2 a, Vector2 b) { for (int i = 0; i + 1 < vieux.Length; i++) if (vieux[i] == a && vieux[i + 1] == b) return true; return false; }
            for (int i = 0; i + 1 < c.Length; i++) { bool neuf = neufs.Any(p => math.all(p.a == P(c[i])) && math.all(p.b == P(c[i + 1]))); Assert.AreNotEqual(Vieux(c[i], c[i + 1]), neuf, "le pan " + i); }
        }

        // ---------- Ce que les travaux disent d'eux ----------

        // Chaque nombre attendu est celui de la réponse, écrit comme le monde écrit les siens.
        static string M(double kg) => TexteDuMonde.Masse(kg);
        static string Lire(DevisDeChantier d) => LignesLues.Lire(MotsDesTravaux.DuCout(d, VilleFigee.Cite()).Concat(MotsDesTravaux.DesEffets(d.Effets)).Concat(d.Atelier == null ? new LigneDite[0] : MotsDesTravaux.DeLAtelier(d.Atelier).ToArray()));
        static void Dit(string texte, params string[] mots) { foreach (string mot in mots) StringAssert.Contains(mot, texte); }

        [Test]
        public void Un_devis_dit_ce_qu_il_coute_ce_qu_il_change_et_ce_que_son_atelier_ferait()
        {
            var cite = VilleFigee.Cite(); var d = VilleFigee.Devis("accepte"); string dit = Lire(d); Dit(dit, "\nDurée : " + d.Jours + " jours\n", "\nOuvriers : " + d.BrasParJour + " bras par jour\n", "\nGrain des journées : " + M(d.GrainKg) + "\n", "\nAu grenier : " + M(cite.GrenierKg) + ", dont " + M(cite.PromisKg) + " promis aux chantiers.\n", "\nBois à abattre : " + M(d.BoisKg) + "\nSur pied : " + M(cite.BoisSurPiedKg) + ".\n", "\nPierre à tirer : " + M(d.PierreKg) + "\nEn place : " + M(cite.PierreEnPlaceKg) + ".\n", "\nNatalité : " + TexteDuMonde.Pourcentage(d.Effets[0].Valeur) + "\n");
            StringAssert.DoesNotContain("pour commencer", dit); StringAssert.DoesNotContain("établi", dit); StringAssert.DoesNotContain("Planches", dit); // la halle n'en a plus
            d = VilleFigee.Devis("atelier"); var a = d.Atelier; dit = Lire(d); void Besoins(params string[] codes) { CollectionAssert.AreEqual(codes, a.Matieres.Select(x => x.Matiere)); foreach (var x in a.Matieres) Dit(dit, "\nIl lui faut : " + x.Nom.ToLowerInvariant() + " : " + MotsDuLivre.Peser(x.KgParJour) + " par jour\n"); } Besoins("fer", "charbon"); Dit(dit, "\nOutils : " + MotsDuLivre.Peser(a.KgParJour) + " par jour\n" + a.Bras + " bras.\nLa ville en manque de " + MotsDuLivre.Peser(a.ManqueKgParJour) + " par jour : tout servira.\n", "\nLeur journée à l'établi : " + MotsDuPlan.Part(a.ALEtabli) + "\n", Mathf.RoundToInt((float)a.ALEtabli * 100) + "\u00A0% à l'établi", Mathf.RoundToInt((float)a.ALaMatiere * 100) + "\u00A0% à chercher la matière", "\nHalle à " + Mathf.RoundToInt((float)a.HalleM) + " m, rivière à " + Mathf.RoundToInt((float)a.RiviereM) + " m.\n");
            StringAssert.DoesNotContain("à porter l'eau", dit, "une forge ne porte pas d'eau"); StringAssert.DoesNotContain("Hors les murs", dit); a.DansLesMurs = false; StringAssert.Contains("\nHors les murs : un siège le fermerait.\n", Lire(d)); d.PlanchesKg = 420; StringAssert.Contains("\nPlanches de la halle : 420 kg\n", Lire(d));
            // Ce que la ville tirerait d'un atelier se dit en toutes lettres : rien si la farine manque, une part s'il en reste, rien encore si la halle est pleine. Ce qui ne servirait à rien est une faute, pas une note.
            d = VilleFigee.Devis("amenagement"); a = d.Atelier; dit = Lire(d); string manque = "\nLa ville en manque de " + M(a.ManqueKgParJour) + " par jour"; LigneDite Ouvrage() => MotsDesTravaux.DeLAtelier(a)[0]; Besoins("farine", "fagots"); Dit(dit, "\nPain : " + MotsDuLivre.Peser(a.KgParJour) + " par jour\n", manque + ", mais faute de farine, il n'y changerait rien.\n", Mathf.RoundToInt((float)a.ALaHalle * 100) + "\u00A0% à porter leur ouvrage à la halle"); StringAssert.DoesNotContain("à porter l'eau", dit, "un four n'en porte pas"); Assert.IsNotNull(Ouvrage().Faute);
            a.UtileKgParJour = 120; Dit(Lire(d), manque + ", mais faute de farine, il n'en ferait que 120 kg.\n"); Assert.IsNull(Ouvrage().Faute); a.Frein = AtelierPrevu.HALLE_PLEINE; Dit(Lire(d), manque + " : le reste attendrait à la halle.\n"); a.UtileKgParJour = a.ManqueKgParJour = 0; Dit(Lire(d), "\nLa ville n'en manque pas : son ouvrage resterait à la halle.\n"); Assert.IsNotNull(Ouvrage().Faute);
            d = VilleFigee.Devis("ouvrage"); Dit(Lire(d), "\nTenue d'un siège : +60 %\n", "\nCommerce : +5 %\n", "\nGrain des journées : " + M(d.GrainKg) + "\nDont " + M(d.AvanceKg) + " au grenier pour commencer.\n"); Assert.IsTrue(MotsDesTravaux.DesEffets(d.Effets).All(l => l.Ton == Ton.Bon));
        }

        // Le monde refuse avec ses mots ; ceux qui trahiraient un identifiant ou un nombre sans unité ne passent pas.
        [Test]
        public void Un_refus_se_dit_au_joueur()
        {
            var d = VilleFigee.Devis("sans_grain"); Assert.IsTrue(d.Chiffre); Assert.AreEqual("Impossible : " + d.Refus + ".", LignesLues.Propre(MotsDesTravaux.Refus(d.Refus))); d = VilleFigee.Devis("sans_place"); Assert.IsFalse(d.Chiffre); Assert.AreEqual("Impossible : un chantier y est déjà ouvert.", MotsDesTravaux.Refus(d.Refus)); Assert.IsNull(MotsDesTravaux.Refus(VilleFigee.Devis("accepte").Refus)); Assert.AreEqual("Le monde refuse ce chantier.", MotsDesTravaux.Refus("tick 33 : cellule 10433"));
        }

        [Test]
        public void Un_chantier_dit_ou_il_en_est_et_ce_qu_on_lui_a_livre()
        {
            string Dire(ChantierLu c) => LignesLues.Lire(MotsDesTravaux.DuReste(c).Concat(MotsDesTravaux.DesEtapes(c)).Concat(MotsDesTravaux.DesLivraisons(c))); var lue = VilleFigee.Cite(); int prevues = 0, sautees = 0; Assert.IsNotEmpty(lue.Chantiers);
            foreach (var c in lue.Chantiers)
            {
                string dit = Dire(c); Dit(dit, "\nReste : " + TexteDuMonde.Jours(c.JoursRestants) + "\n", "\nGrain des journées à venir : " + M(c.GrainRestantKg) + "\n", "\nBois livré : " + M(c.BoisLivreKg) + "\n" + M(c.BoisLivreKg) + " sur " + M(c.BoisKg) + ".\n", "\nPierre livrée : " + M(c.PierreLivreeKg) + "\n" + M(c.PierreLivreeKg) + " sur " + M(c.PierreKg) + ".\n", "\nAu travail hier : " + c.Bras + " bras\n");
                foreach (var e in c.Etapes) if (e.Prevue) { prevues++; StringAssert.Contains("\n" + e.Dite + " : " + (e.Part <= 0 ? "à venir" : e.Part >= 1 ? "faite" : Mathf.FloorToInt((float)e.Part * 100) + "\u00A0%") + "\n", dit); } else { sautees++; StringAssert.DoesNotContain(e.Dite, dit, "une étape qu'il saute"); }
            }
            Assert.Greater(prevues, 6); Assert.Greater(sautees, 0); var un = lue.Chantiers[0]; Assert.Greater(un.PlanchesKg, 0); StringAssert.Contains("\n" + M(un.PlanchesLivreesKg) + " sur " + M(un.PlanchesKg) + ".\n", Dire(un)); StringAssert.DoesNotContain("Planches", Dire(lue.Chantiers[1]));
            StringAssert.Contains("\nFondations : faite\n", Dire(un)); StringAssert.Contains("\nToit : à venir\n", Dire(lue.Chantiers[1])); Assert.AreEqual((float)(un.BoisLivreKg / un.BoisKg), MotsDesTravaux.DesLivraisons(un).Trouver("livre:bois").Part);
        }

        // Chaque arrêt que le moteur sait dire a ses mots ; un chantier arrêté ne dit pas qu'on y travaille.
        [Test]
        public void Un_chantier_arrete_dit_pourquoi()
        {
            var mots = new[] { "sans_grain", "sans_bras", "place_assiegee", "payeur_absent", "reserve", "metiers_non_calcules" }.Select(MotsDesTravaux.Arret).ToArray(); CollectionAssert.AllItemsAreUnique(mots); foreach (string m in mots) { LignesLues.Propre(m); StringAssert.StartsWith("À l'arrêt : ", m); }
            var c = VilleFigee.Cite().Chantiers[0]; LigneDite Bras() => MotsDesTravaux.DuReste(c).Trouver("bras"); Assert.IsNull(Bras().Faute); c.Arret = "sans_grain"; c.Bras = 0; Assert.AreEqual(("personne", mots[0], (string)null), (Bras().Mesures.Single(), Bras().Faute, Bras().Note)); c.Arret = null; Assert.AreEqual(("personne", (string)null, "Les premiers bras arrivent au jour suivant."), (Bras().Mesures.Single(), Bras().Faute, Bras().Note));
        }
    }
}
