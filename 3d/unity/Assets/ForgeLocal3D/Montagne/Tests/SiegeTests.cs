using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // L'assiégeant devant Chambéry : où ses machines et ses tentes se posent, et comment un trébuchet tire. Le camp se juge contre les murs, les rues, l'eau et les maisons du site, pas contre
    // la grille qui l'a placé.
    public sealed class SiegeTests
    {
        const string RACINE = "Assets/ForgeLocal3D/Montagne/";
        const int HOMMES = 2000; // une armée de ce que le monde envoie sous ses murs
        static KitCharge kit; static ReglagesDeMontagne reglages; static readonly Dictionary<(int, int, int), PlanDuSiege> plans = new Dictionary<(int, int, int), PlanDuSiege>();

        [OneTimeSetUp] public void Ouvrir() { reglages = AssetDatabase.LoadAssetAtPath<ReglagesDeMontagne>(RACINE + "Reglages/Reglages.asset"); Assert.IsNotNull(reglages); kit = new KitCharge(reglages.kit); plans.Clear(); }

        static PlanDuSiege Tracer(int pan, int hommes, int machines) => new PlanDuSiege(CiteDeMontagneTests.Site(), CiteDeMontagneTests.Site().Enceintes[0], CiteDeMontagneTests.Terrain(), pan, PlanDuSiege.TentesPour(hommes), machines);
        static PlanDuSiege Plan(int pan, int hommes = HOMMES, int machines = 2) { if (!plans.TryGetValue((pan, hommes, machines), out var p)) plans[(pan, hommes, machines)] = p = Tracer(pan, hommes, machines); return p; }

        static float2 P(Vector2 v) => new float2(v.x, v.y);
        static float2 P(Vector3 v) => new float2(v.x, v.y);
        static float Loin(float2 a, float2 b, float2 p) { float2 e = b - a; return math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e)))); }
        static float LoinDesMurs(float2 p) { var c = CiteDeMontagneTests.Site().Enceintes[0].Contour; float d = float.MaxValue; for (int i = 0; i + 1 < c.Length; i++) d = math.min(d, Loin(P(c[i]), P(c[i + 1]), p)); return d; }
        static IEnumerable<Detail> Tout(PlanDuSiege p) => p.Tentes.Concat(p.Objets);
        static Emprise Sol(string piece, float2 ou, float cap) { var q = kit.Piece(kit.Rang(piece)); return Emprise.De(ou, cap, new float2(q.bas.x, q.bas.z), new float2(q.haut.x, q.haut.z)); }

        // ---------- Le camp ----------

        // Devant les prés du sud, la colline de l'est et la rivière du nord.
        [TestCase(9)] [TestCase(14)] [TestCase(19)] public void Le_camp_et_les_machines_se_tiennent_hors_de_portee_des_murs(int pan)
        {
            var p = Plan(pan); Assert.AreEqual(2, p.Engins.Count, "les machines que le monde dit"); Assert.GreaterOrEqual(p.NombreDeTentes, PlanDuSiege.TentesPour(HOMMES) * 9 / 10, "presque toute l'armée a sa tente");
            foreach (var e in p.Engins) Assert.Greater(LoinDesMurs(e.ou.xz), PlanDuSiege.HORS_DE_TRAIT - 1, "une machine"); foreach (var d in p.Tentes) Assert.Greater(LoinDesMurs(d.ou.xz), PlanDuSiege.A_COUVERT - 5, d.piece);
        }

        [TestCase(9)] [TestCase(14)] [TestCase(19)] public void Le_camp_laisse_libres_les_rues_l_eau_et_les_maisons(int pan)
        {
            var s = CiteDeMontagneTests.Site(); var p = Plan(pan); int vus = 0; foreach (var d in Tout(p))
            {
                float2 o = d.ou.xz; vus++; foreach (var r in s.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) Assert.Greater(Loin(P(r.Axe[i]), P(r.Axe[i + 1]), o), r.LargeurM / 2, d.piece + " sur une rue"); for (int i = 0; i + 1 < s.Eau.Length; i++) Assert.Greater(Loin(P(s.Eau[i]), P(s.Eau[i + 1]), o), s.LargeurDeLEau / 2, d.piece + " dans la rivière");
                foreach (var l in s.Lots) { float2 q = o - P(l.A); float x = math.dot(q, P(l.Vers)), z = math.dot(q, P(l.VersLeFond)); Assert.IsFalse(x > 0 && x < l.Largeur && z > 0 && z < l.Fond, d.piece + " dans une parcelle"); }
            }
            Assert.Greater(vus, 200, "un camp se compte en centaines de choses");
        }

        [TestCase(9)] [TestCase(14)] [TestCase(19)] public void Deux_tentes_ne_se_touchent_pas_et_chacune_tient_au_sol(int pan)
        {
            var p = Plan(pan); var sol = CiteDeMontagneTests.Terrain(); const float CORDES = 0.55f; var tentes = p.Tentes.Where(d => d.piece.StartsWith("tente") || d.piece.StartsWith("pavillon")).ToList(); Assert.AreEqual(p.NombreDeTentes, tentes.Count);
            var emprises = tentes.Select(d => { var e = Sol(d.piece, d.ou.xz, d.cap); e.bornes += new float4(CORDES, CORDES, -CORDES, -CORDES); return e; }).ToList();
            for (int i = 0; i < emprises.Count; i++) for (int k = 0; k < i; k++) if (math.distance(emprises[i].origine, emprises[k].origine) < 12) Assert.IsFalse(Emprise.Touchent(emprises[i], emprises[k]), tentes[i].piece + " et " + tentes[k].piece + " en " + tentes[i].ou);
            foreach (var d in tentes) { float2 g = new float2(sol(d.ou.x + 3, d.ou.z) - sol(d.ou.x - 3, d.ou.z), sol(d.ou.x, d.ou.z + 3) - sol(d.ou.x, d.ou.z - 3)) / 6; Assert.Less(math.length(g), 0.3f, d.piece + " : la pente"); Assert.Less(math.abs(d.ou.y - sol(d.ou.x, d.ou.z)), 0.6f, d.piece + " : au sol"); }
        }

        // Le monde bâtit une machine de plus, des hommes désertent : on ne démonte pas le camp pour autant.
        [Test] public void Une_machine_de_plus_ne_deplace_rien()
        {
            static List<string> Dire(IEnumerable<Detail> l) => l.Select(d => d.piece + " " + math.round(d.ou.x * 10) + " " + math.round(d.ou.z * 10) + " " + math.round(d.cap)).ToList(); var deux = Plan(9); CollectionAssert.AreEqual(Dire(Tout(deux)), Dire(Tout(Tracer(9, HOMMES, 2))), "le même siège a toujours le même camp");
            foreach (int n in new[] { 0, 1, 3, 5 }) { var p = Plan(9, HOMMES, n); Assert.AreEqual(n, p.Engins.Count); CollectionAssert.AreEqual(Dire(deux.Tentes), Dire(p.Tentes), n + " machines : les tentes"); for (int k = 0; k < math.min(n, 2); k++) Assert.AreEqual(deux.Engins[k].ou, p.Engins[k].ou, n + " machines : la machine " + k); }
            CollectionAssert.AreEqual(Dire(deux.Tentes), Dire(Plan(9, HOMMES - 90).Tentes), "quelques déserteurs"); Assert.Less(Plan(9, 600).NombreDeTentes, deux.NombreDeTentes / 2, "une petite armée a un petit camp");
            for (int i = 0; i < 5; i++) for (int k = 0; k < i; k++) Assert.Greater(math.distance(Plan(9, HOMMES, 5).Engins[i].ou.xz, Plan(9, HOMMES, 5).Engins[k].ou.xz), 18, "deux machines ont chacune leur place");
        }

        // Du chemin de ronde, on voit ses tentes : rien ne reste debout qui les cacherait.
        [TestCase(9)] public void Du_mur_on_voit_le_camp(int pan)
        {
            var p = Plan(pan); var sol = CiteDeMontagneTests.Terrain(); var c = CiteDeMontagneTests.Site().Enceintes[0].Contour; float2 mur = (P(c[pan]) + P(c[pan + 1])) / 2; float oeil = sol(mur.x, mur.y) + 9.5f, loin = math.distance(mur, p.Camp), tente = sol(p.Camp.x, p.Camp.y) + 3; int caches = 0, vus = 0;
            for (float f = 90; f < loin - 8; f += 4) { float2 q = math.lerp(mur, p.Camp, f / loin); if (sol(q.x, q.y) + 14 < math.lerp(oeil, tente, f / loin)) continue; vus++; if (!p.Tombe(q, 0.6f)) caches++; } Assert.Greater(vus, 15, "la forêt se dressait entre les deux"); Assert.Less(caches, vus / 6, "ce qui cacherait encore le camp");
        }

        [Test] public void Chacun_sait_faire_ce_que_le_camp_lui_demande()
        {
            var p = Plan(9, HOMMES, 5); Assert.Greater(p.Gens.Count, 100); Assert.AreEqual(5 * 8, p.Gens.Count(h => h.engin >= 0), "huit par machine"); foreach (var d in Tout(p)) Assert.IsTrue(kit.Connait(d.piece), "le kit n'a pas « " + d.piece + " »");
            foreach (var h in p.Gens)
            {
                var corps = reglages.corps[h.corps]; Assert.AreEqual(0, h.etapes[0].quand); for (int k = 0; k < h.etapes.Length; k++)
                {
                    var e = h.etapes[k]; if (k > 0) Assert.Greater(e.quand, h.etapes[k - 1].quand, e.geste); Assert.DoesNotThrow(() => corps.Trouver(e.geste)); if (e.pas != null) Assert.DoesNotThrow(() => corps.Trouver(e.pas));
                    foreach (string quoi in new[] { e.charge, e.porte }) if (quoi != null) Assert.IsTrue(corps.prises.Any(q => q.nom == quoi), corps.id + " ne tient pas « " + quoi + " »");
                }
            }
        }

        // ---------- Le tir ----------

        // Une pierre arrive exactement où on la vise, au moment dit, et part à quarante-cinq degrés.
        [Test] public void La_pierre_arrive_ou_on_la_vise()
        {
            foreach (var vers in new[] { new float3(240, 5, 0), new float3(-150, -20, 180), new float3(10, 30, -300) })
            {
                var de = new float3(7, 300, -9); var (v, duree) = TirDeTrebuchet.Vol(de, de + vers); Assert.Less(math.distance(TirDeTrebuchet.EnVol(de, v, duree), de + vers), 0.05f); Assert.AreEqual(math.length(v.xz), v.y, 1e-3f);
            }
            Assert.AreEqual(50, TirDeTrebuchet.Vitesse, 2, "ce que sa huche de treize tonnes lui donne, en m/s"); float portee = TirDeTrebuchet.Vitesse * TirDeTrebuchet.Vitesse / 9.81f; Assert.That(portee, Is.InRange(PlanDuSiege.HORS_DE_TRAIT + 20, 330), "il porte au-delà des arbalètes");
        }

        // Le bras, la fronde et la pierre ne sautent jamais, ni quand le treuil prend la suite, ni d'un tour au suivant.
        [TestCase(150)] [TestCase(300)] [TestCase(75)] public void Le_trebuchet_ne_saute_jamais_d_une_image_a_l_autre(float tour)
        {
            const float IMAGE = 1 / 60f; float2 Poche(PoseDeTrebuchet p) => new float2(-TirDeTrebuchet.BRAS * math.cos(p.bras) + TirDeTrebuchet.FRONDE * math.cos(p.fronde), TirDeTrebuchet.BRAS * math.sin(p.bras) + TirDeTrebuchet.FRONDE * math.sin(p.fronde)); var avant = TirDeTrebuchet.A(0, tour); float pire = 0, bas = float.MaxValue; int charges = 0, tenus = 0;
            for (int k = 1; k * IMAGE < tour * 2; k++)
            {
                var p = TirDeTrebuchet.A(k * IMAGE % tour, tour); float d = math.distance(Poche(p), Poche(avant)); bool ramene = k * IMAGE % tour > TirDeTrebuchet.BALANCE + IMAGE; pire = math.max(pire, d / IMAGE); Assert.Less(d, ramene ? 0.06f : 1.1f, "la poche, à " + k * IMAGE + " s"); Assert.Less(math.abs(p.bras - avant.bras), 0.12f, "le bras, à " + k * IMAGE + " s"); bas = math.min(bas, TirDeTrebuchet.AXE + Poche(p).y); if (p.chargee) charges++; if (p.corde) tenus++; avant = p;
            }
            Assert.That(pire, Is.InRange(TirDeTrebuchet.Vitesse * 0.9f, TirDeTrebuchet.Vitesse * 1.3f), "au plus vite, la poche va comme la pierre qu'elle lance"); Assert.Greater(bas, 0.3f, "la poche glisse sur sa goulotte, elle n'y entre pas"); Assert.Greater(charges, 0); Assert.Greater(tenus, charges, "on le ramène plus longtemps qu'il n'attend");
        }

        [Test] public void La_pierre_quitte_la_fronde_puis_on_en_remet_une()
        {
            float tour = 150; Assert.IsTrue(TirDeTrebuchet.A(TirDeTrebuchet.Part * 0.9f, tour).chargee); Assert.IsFalse(TirDeTrebuchet.A(TirDeTrebuchet.Part + 0.05f, tour).chargee); Assert.IsFalse(TirDeTrebuchet.A(TirDeTrebuchet.BALANCE, tour).chargee); Assert.IsTrue(TirDeTrebuchet.A(tour - 0.1f, tour).chargee);
            var arme = TirDeTrebuchet.A(tour - 0.05f, tour); Assert.AreEqual(TirDeTrebuchet.ARME, arme.bras, 1e-3f, "tenu, le bras est au bas de sa course"); var muet = TirDeTrebuchet.A(500, tour, true); Assert.AreEqual(TirDeTrebuchet.DEBOUT, muet.bras, 1e-3f, "sans rien à battre, il reste debout"); Assert.IsFalse(muet.chargee || muet.corde);
        }

        // La cadence dit quand une pierre frappe ; de là vient quand elle part.
        [Test] public void Une_pierre_frappe_a_l_heure_dite()
        {
            var c = new Cadence { premiere = 297.1, tour = 300, ecart = 0.7f }; const float VOLE = 7.2f; foreach (int rang in new[] { 0, 1, 4 }) for (int tir = 0; tir < 3; tir++) { double coup = c.premiere - rang * c.ecart + tir * c.tour, t = c.Depuis(rang, coup, VOLE) - tir * c.tour; Assert.AreEqual(TirDeTrebuchet.Part + VOLE, t, 1e-3, "machine " + rang + ", tir " + tir); }
        }

        // Hors les murs d'une ville assiégée ne restent ni bête, ni haie, ni clôture ; dedans, en paix, et pour tout le reste, rien ne change.
        [Test] public void Devant_l_ennemi_ni_bete_ni_cloture()
        {
            var murs = CiteDeMontagneTests.Site().Enceintes[0].Contour.Select(P).ToArray(); float2 pre = new float2(60, -260), place = 0;
            foreach (string b in new[] { "vache_0", "mouton_1", "boeufs", "cheval_1", "porcelet", "poule_0", "chevre_0" }) { Assert.IsTrue(kit.Connait(b), b); Assert.IsFalse(CiteDeMontagne.Reste(b, pre, murs), b + " devant l'ennemi"); Assert.IsTrue(CiteDeMontagne.Reste(b, place, murs), b + " chassée de la place"); Assert.IsTrue(CiteDeMontagne.Reste(b, pre, null), b + " rentrée en paix"); }
            foreach (string b in new[] { "cloture_osier_0", "cloture_perches_1", "cloture_pieux_0", "haie_haute", "haie_taillee", "muret_1", "tete_de_muret", "claie", "portillon", "mur_de_clos_0", "pilier_de_clos", "mur_enduit_1" }) { Assert.IsTrue(kit.Connait(b), b); Assert.IsFalse(CiteDeMontagne.Reste(b, pre, murs), b + " devant l'ennemi"); Assert.IsTrue(CiteDeMontagne.Reste(b, place, murs), b + " rasée dans la ville"); }
            foreach (string c in new[] { "meule", "charrette", "chevre", "chevalets", "mur_rompu_0", "vigne" }) { Assert.IsTrue(kit.Connait(c), c); Assert.IsTrue(CiteDeMontagne.Reste(c, pre, murs), c + " n'est ni une bête ni une clôture"); }
        }

        // ---------- Les guetteurs ----------

        // Une ville ronde, telle que ses murs s'y comptent : dehors est à droite, de `a` vers `b`.
        static List<PanDeMur> Ronde(int nombre)
        {
            float2 Au(int k) { math.sincos(2 * math.PI * k / nombre, out float s, out float c); return 200 * new float2(c, s); }
            return Enumerable.Range(0, nombre).Select(k => new PanDeMur { rang = k, a = Au(k), b = Au(k + 1), debut = 2, pas = 3, pieds = Enumerable.Range(0, (int)((math.distance(Au(k), Au(k + 1)) - 4) / 3)).Select(i => 280f + i * 0.2f).ToArray(), graine = (uint)k + 1, ouvrage = ClientCite.ENCEINTE }).ToList();
        }

        // Le guet tient les murs debout, plus serré face au camp ; il quitte le pan que l'on bat et celui qui est tombé, et il ne compte jamais plus d'hommes que la garnison n'en donne.
        [Test] public void Le_guet_tient_les_murs_debout_et_regarde_le_camp()
        {
            var pans = Ronde(16); var camp = new float2(600, 0); int battu = 0; var tombe = pans[1]; typeof(PanDeMur).GetProperty("Perce").SetValue(tombe, true); var postes = GuetteursDeLaCite.Poster(pans, 100000, battu, camp);
            Assert.Greater(postes.Count, 40); Assert.IsFalse(postes.Any(p => p.pan.rang == battu || p.pan == tombe), "on veille sur un mur que l'ennemi bat, ou qui n'est plus là"); Assert.AreEqual(GuetteursDeLaCite.CORPS, reglages.gardes.Select(c => c.id));
            foreach (var p in postes) foreach (var e in p.homme.etapes)
                {
                    float2 q = e.ou.xz - p.pan.a; float s = math.dot(q, p.pan.Sens), dedans = math.dot(q, p.pan.Dedans); Assert.IsTrue(s > p.pan.debut && s < p.pan.Fin && dedans > 0.6f && dedans < 1.62f, "un guetteur dans le vide : " + s + " et " + dedans); Assert.AreEqual(p.pan.Chemin(s), e.ou.y, 0.001f);
                    Assert.Greater(math.dot(new float2(math.sin(e.cap), math.cos(e.cap)), -p.pan.Dedans), 0.6f, "il tourne le dos à l'ennemi"); Assert.IsNotNull(reglages.gardes[p.homme.corps].Trouver(e.geste).nom);
                }
            float Serre(Func<PanDeMur, bool> ou) => pans.Where(p => p.rang != battu && !p.Perce && ou(p)).Sum(p => p.Longueur) / postes.Count(p => ou(p.pan)); bool Face(PanDeMur p) => math.dot(-p.Dedans, new float2(1, 0)) > 0.75f; bool Dos(PanDeMur p) => math.dot(-p.Dedans, new float2(1, 0)) < -0.5f; Assert.Less(Serre(Face) * 2, Serre(Dos), "face au camp, le guet n'est pas plus serré");
            Assert.AreEqual(30, GuetteursDeLaCite.Poster(pans, 30 * GuetteursDeLaCite.PAR_GUETTEUR + 1, battu, camp).Count); Assert.IsEmpty(GuetteursDeLaCite.Poster(pans, 0, battu, camp), "une ville sans hommes a des guetteurs"); Assert.IsTrue(GuetteursDeLaCite.Poster(pans, 100000, -1, camp).Any(p => p.pan.rang == battu), "les machines se taisent, et le mur reste désert");
        }
    }
}
