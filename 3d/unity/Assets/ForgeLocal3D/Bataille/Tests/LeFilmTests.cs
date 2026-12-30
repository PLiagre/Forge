using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Bataille;
using Forge.Montagne;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille.Tests
{
    // Le film d'une bataille et les hommes qui le jouent, sur les deux batailles que le service rend : l'écran compte les mêmes debout, les mêmes tombés et les mêmes fuyards que le monde, sans saut.
    public sealed class LeFilmTests
    {
        // Des gestes qui durent ce que dure un geste ; aucun corps n'est lu.
        internal static GesteCuit[] Gestes()
        {
            var t = new GesteCuit[Soldats.CORPS.Length * HommesDeBataille.GESTES]; for (int c = 0; c < Soldats.CORPS.Length; c++) for (int g = 0; g < HommesDeBataille.GESTES; g++) t[c * HommesDeBataille.GESTES + g] = new GesteCuit { debut = 0, images = 24, cadence = 24, duree = 1, vitesse = 1.2f, instant = 0.5f, boucle = Soldats.Boucle((Mouvement)g) }; return t;
        }
        internal static MiseEnScene Jouer(BatailleLue b, double temps = 0) { var film = new Film(b); film.AllerA(temps); return new MiseEnScene(film, new HommesDeBataille(b, Gestes(), (i, rang) => HabitsDeBataille.Corps(b.Troupes[i], rang, 0, false, (uint)(i * 1000 + rang)))); }
        static IEnumerable<TestCaseData> Batailles() { yield return new TestCaseData(ClientBatailleTests.RaseCampagne).SetName("{m}(rase campagne)"); yield return new TestCaseData(ClientBatailleTests.Assaut).SetName("{m}(assaut)"); }

        static void Comparer(MiseEnScene s, PasDeBataille p, string quand)
        {
            for (int i = 0; i < p.Troupes.Length; i++) { var e = p.Troupes[i]; var (debout, tombes, partis) = s.Hommes.Compter(i); Assert.AreEqual((e.Hommes, e.Morts + e.Blesses, e.Fuyards), (debout, tombes, partis), quand + ", troupe " + i + " : debout, tombés, partis"); }
        }

        [TestCaseSource(nameof(Batailles))] public void Au_bout_de_chaque_pas_les_hommes_sont_ceux_que_le_monde_compte(BatailleLue b)
        {
            using (var s = Jouer(b)) { int tombes = 0; Comparer(s, b.Deroulement[0], "au départ"); for (int k = 1; k < b.Deroulement.Count; k++) { for (int m = 0; m < 5; m++) { s.Avancer(b.PasS / 5); tombes += s.Tombes.Count; } Comparer(s, b.Deroulement[k], "au pas " + k); } Assert.AreEqual(b.Deroulement[^1].Troupes.Sum(e => e.Morts + e.Blesses), tombes, "chacun n'est tombé qu'une fois"); Assert.Greater(tombes, 50, "une bataille sans mort ne prouve rien"); }
        }

        // À la plus grande vitesse, une image saute plusieurs dixièmes d'un pas, ou un pas entier : personne n'y est oublié.
        [TestCaseSource(nameof(Batailles))] public void Une_image_trop_longue_n_oublie_personne(BatailleLue b)
        {
            using (var s = Jouer(b)) { while (s.Film.Temps < s.Film.Fin) s.Avancer(17.3); Comparer(s, b.Deroulement[^1], "à la fin"); }
        }

        [TestCaseSource(nameof(Batailles))] public void On_entre_au_milieu_d_une_bataille_avec_les_memes_comptes(BatailleLue b)
        {
            int milieu = b.Deroulement.Count * 3 / 4; using (var s = Jouer(b, milieu * (double)b.PasS)) { Comparer(s, b.Deroulement[milieu], "en entrant"); Assert.IsTrue(s.Hommes.Tous.Any(h => h.etat == EtatDHomme.Tombe), "les morts sont déjà à terre"); s.Avancer(b.PasS); Comparer(s, b.Deroulement[milieu + 1], "un pas plus loin"); }
        }

        // D'une image à l'autre, un homme ne va pas plus vite qu'un cheval au galop : aucun saut entre deux lectures du monde.
        [Test] public void Personne_ne_saute_d_un_pas_a_l_autre()
        {
            const float IMAGE = 1 / 15f, GALOP = 16; var b = ClientBatailleTests.RaseCampagne; using (var s = Jouer(b))
            {
                var avant = s.Hommes.Tous.ToArray(); float pire = 0, trajet = 0; for (int k = 0; k < 90 * 15; k++) { s.Avancer(IMAGE); var tous = s.Hommes.Tous; for (int i = 0; i < tous.Length; i++) { if (tous[i].etat == EtatDHomme.Absent) continue; float d = math.distance(tous[i].ou, avant[i].ou); trajet += d; pire = math.max(pire, d / IMAGE); } tous.CopyTo(avant); }
                Assert.Less(pire, GALOP, "le plus rapide, en m/s"); Assert.Greater(trajet / avant.Length, 30, "les armées ont marché");
            }
        }

        // Un camp est plein de tentes : une troupe le traverse sans qu'un homme passe au travers d'une toile, sans que personne y reste pris, et se retrouve en rangs plus loin.
        [Test] public void Une_troupe_passe_un_camp_sans_traverser_une_tente()
        {
            const int CAMP = 9, APRES = 19; const float IMAGE = 1 / 30f; var b = ClientBatailleTests.RaseCampagne; var tentes = new List<Emprise>(); var passent = new List<int>();
            for (int i = 0; i < b.Troupes.Length; i++)
            {
                float2 ou = b.Deroulement[CAMP].Troupes[i].Place, de = b.Deroulement[0].Troupes[i].Place, vers = b.Deroulement[APRES].Troupes[i].Place; if (math.distance(ou, de) < 30 || math.distance(vers, ou) < 30 || b.Deroulement[APRES].Troupes[i].Attitude != Attitude.Marche) continue; passent.Add(i);
                float2 sens = math.normalize(vers - ou), cote = new float2(-sens.y, sens.x); for (int k = -4; k <= 4; k++) { var tente = new Emprise { origine = ou + cote * (k * 8.4f), sens = cote, bornes = new float4(-3.1f, -1.6f, 3.1f, 1.6f) }; var allee = tente; allee.bornes += new float4(-2, -2, 2, 2); if (!tentes.Any(q => Emprise.Touchent(q, allee))) tentes.Add(tente); }
            }
            Assert.Greater(passent.Count, 2, "des troupes marchent au travers du camp"); var place = PlaceFoulee.Vide(); place.presente = true; place.camp.Rendre(); place.camp = Ecarts.Autour(tentes.ToArray()); var plat = new Relief { hauteurs = new Unity.Collections.NativeArray<float>(4, Unity.Collections.Allocator.Persistent), maille = 1e5f, cote = 2 };
            try
            {
                using (var s = Jouer(b))
                {
                    s.Hommes.Fouler(place, plat); int longent = 0; float dedans = float.MaxValue; while (s.Film.Temps < APRES * (double)b.PasS) { s.Avancer(IMAGE); var tous = s.Hommes.Tous; for (int k = 0; k < tous.Length; k++) if (tous[k].etat == EtatDHomme.EnRang) { float d = place.camp.Loin(tous[k].ou, out _); if (d < 1) longent++; dedans = math.min(dedans, d); } }
                    Assert.Greater(longent, 5000, "ils ont longé les tentes"); Assert.Greater(dedans, 0, "personne n'est passé au travers"); foreach (int i in passent) for (int p = 0; p < s.Hommes.Debout(i); p++) { float2 h = s.Hommes.Tous[s.Hommes.Homme(i, p)].ou, ou = b.Deroulement[APRES].Troupes[i].Place, camp = b.Deroulement[CAMP].Troupes[i].Place; Assert.Greater(math.dot(h - camp, math.normalize(ou - camp)), 6, "troupe " + i + ", homme " + p + " : resté pris dans les tentes"); }
                }
            }
            finally { place.Rendre(); plat.hauteurs.Dispose(); }
        }

        // Chacun reste avec sa troupe : l'œil voit les rangs que le monde a posés.
        [Test] public void Une_troupe_qui_marche_est_ou_le_monde_la_met()
        {
            var b = ClientBatailleTests.RaseCampagne; using (var s = Jouer(b)) for (int k = 1; k <= 20; k++)
            {
                for (int m = 0; m < 25; m++) s.Avancer(b.PasS / 25); for (int i = 0; i < b.Troupes.Length; i++) { var e = b.Deroulement[k].Troupes[i]; if (e.Attitude != Attitude.Marche && e.Attitude != Attitude.Immobile) continue; float2 m = 0; int n = s.Hommes.Debout(i); for (int p = 0; p < n; p++) m += s.Hommes.Tous[s.Hommes.Homme(i, p)].ou; Assert.Less(math.distance(m / n, e.Place), 3.5f, "au pas " + k + ", la troupe " + i); }
            }
        }

        // ---------- Le film ----------

        static BatailleLue Debut(int pas) { var b = ClientBatailleTests.RaseCampagne; return new BatailleLue { Identifiant = b.Identifiant, PasS = b.PasS, Etat = BatailleLue.EN_COURS, Champ = b.Champ, Camps = b.Camps, Troupes = b.Troupes, Deroulement = b.Deroulement.Take(pas).ToList(), Ordres = new List<OrdreInscrit>(), Pas = pas - 1 }; }

        [Test] public void Le_film_attend_la_suite_et_refuse_un_trou()
        {
            var b = ClientBatailleTests.RaseCampagne; var film = new Film(Debut(3)); Assert.AreEqual((10.0, 2), (film.Fin, film.Dernier)); Assert.AreEqual(10, film.Avancer(60)); Assert.AreEqual(0, film.Avancer(1), "il attend");
            film.Ajouter(b.Deroulement.Skip(2).Take(2).ToList()); Assert.AreEqual(3, film.Dernier, "un pas connu ne compte pas deux fois"); Assert.AreEqual(2, film.Avancer(2)); StringAssert.Contains("le pas 4", Assert.Throws<InvalidOperationException>(() => film.Ajouter(b.Deroulement.Skip(5).Take(1).ToList())).Message);
            Assert.IsNull(film.Issue); film.Ajouter(new List<PasDeBataille>(), b.Issue); Assert.AreSame(b.Issue, film.Issue); Assert.Throws<InvalidOperationException>(() => new Film(Debut(0)));
        }

        [Test] public void Entre_deux_pas_une_troupe_glisse_et_se_tourne_par_le_plus_court()
        {
            var b = Debut(2); var a = b.Deroulement[0].Troupes[0]; var fin = a; fin.Place = a.Place + new Vector2(10, 0); fin.Face = new Vector2(-1, 0); a.Face = new Vector2(0, 1); var pas = new List<PasDeBataille>(); foreach (var e in new[] { a, fin }) { var troupes = b.Deroulement[0].Troupes.ToArray(); troupes[0] = e; pas.Add(new PasDeBataille { Pas = pas.Count, Troupes = troupes, Faits = new FaitDeBataille[0] }); }
            b.Deroulement = pas; var film = new Film(b); film.Avancer(2.5); var t = film.Troupe(0); Assert.AreEqual(a.Place.x + 5, t.centre.x, 1e-3f); Assert.AreEqual(2, t.elan.x, 1e-3f, "sa vitesse, en m/s"); Assert.AreEqual(-math.sqrt(0.5f), t.face.x, 1e-3f); Assert.AreEqual(math.sqrt(0.5f), t.face.y, 1e-3f);
        }

        // ---------- Le meneur ----------

        // Un monde qui rend, quand on le lui demande, les pas de la vraie bataille.
        sealed class FauxMonde { public int joues, demandes; public bool muet; readonly BatailleLue b = ClientBatailleTests.RaseCampagne; public Lecture<BatailleLue> Jouer(int pas) { demandes++; if (muet) return Lecture<BatailleLue>.Absent("coupé"); int n = Math.Min(b.Deroulement.Count - 1, joues + pas); var d = Debut(1); d.Deroulement = b.Deroulement.Skip(joues).Take(n - joues + 1).ToList(); joues = n; d.Pas = n; if (n == b.Deroulement.Count - 1) { d.Etat = BatailleLue.FINIE; d.Issue = b.Issue; } return Lecture<BatailleLue>.De(d); } }
        static void Attendre(Meneur m, double heure) { for (int k = 0; k < 400 && m.EnVol; k++) { System.Threading.Thread.Sleep(1); m.Pas(0, heure); } }

        [Test] public void Le_monde_ne_joue_que_ce_que_le_film_va_montrer()
        {
            var monde = new FauxMonde(); var film = new Film(Debut(1)); var m = new Meneur(Debut(1), film, monde.Jouer, film.Avancer); double heure = 0; for (int k = 0; k < 30; k++) { m.Pas(0.05f, heure += 0.05); Attendre(m, heure); } Assert.AreEqual(0, monde.demandes, "en pause, le monde ne joue pas"); Assert.AreEqual(0, film.Temps);
            m.Reprendre(); m.Vitesse = 1; for (int k = 0; k < 20 * 20; k++) { m.Pas(0.05f, heure += 0.05); Attendre(m, heure); Assert.LessOrEqual(film.Fin - film.Temps, 2 * film.PasS, "l'avance prise sur le film, en secondes : un ordre donné maintenant vaut au pas suivant"); } Assert.Greater(film.Temps, 15, "en vingt secondes"); m.Vitesse = 8; for (int k = 0; k < 20 * 300 && !m.Finie; k++) { m.Pas(0.05f, heure += 0.05); Attendre(m, heure); }
            Assert.IsTrue(m.Finie); Assert.AreSame(ClientBatailleTests.RaseCampagne.Issue, film.Issue); int demandes = monde.demandes; m.Pas(1, heure + 5); Assert.AreEqual(demandes, monde.demandes, "une bataille finie ne se demande plus");
        }

        [Test] public void Un_monde_muet_se_dit_et_se_redemande()
        {
            var monde = new FauxMonde { muet = true }; var film = new Film(Debut(1)); var m = new Meneur(Debut(1), film, monde.Jouer, film.Avancer); m.Reprendre(); m.Pas(0.05f, 0); Attendre(m, 0); Assert.AreEqual("coupé", m.Absence); m.Pas(0.05f, 0.1); Assert.AreEqual(1, monde.demandes, "il ne le harcèle pas"); monde.muet = false; m.Pas(0.05f, 5); Attendre(m, 5); Assert.IsNull(m.Absence); Assert.Greater(film.Dernier, 0);
        }

        [Test] public void Les_allures_montent_et_descendent()
        {
            var film = new Film(Debut(1)); var m = new Meneur(Debut(1), film, _ => null, film.Avancer); Assert.IsTrue(m.EnPause); m.Accelerer(); Assert.AreEqual((false, Meneur.ORDINAIRE), (m.EnPause, m.Vitesse), "la première pression relance"); for (int k = 0; k < 9; k++) m.Accelerer(); Assert.AreEqual(Meneur.VITESSES[^1], m.Vitesse); for (int k = 0; k < 9; k++) m.Ralentir(); Assert.AreEqual(Meneur.VITESSES[0], m.Vitesse);
        }
    }
}
