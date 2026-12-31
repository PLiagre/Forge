using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Bataille;
using Forge.Montagne;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using Unity.Collections;
using Unity.Mathematics;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Forge.Bataille.Tests
{
    // Une place dressée sur le papier : ses murs et ses portes là où le monde les met, à plat et sans une pierre. Ce que le monde perce ou ouvre s'y ouvre, comme dans la ville.
    sealed class PlaceNue : IDisposable
    {
        const float PASSAGE = 1.6f, FLANC = 5; readonly PlaceAssaillie lue; readonly List<GameObject> objets = new List<GameObject>(); readonly HashSet<int> percees = new HashSet<int>(), ouvertes = new HashSet<int>(); readonly PorteDeMur[] portes;
        public readonly PlaceDeCombat Place; public readonly Relief Relief = new Relief { hauteurs = new NativeArray<float>(4, Allocator.Persistent), maille = 1e5f, cote = 2 };

        public PlaceNue(BatailleLue b)
        {
            lue = b.Champ.Place; var pans = lue.Pans.Select(p => { float2 a = p.A, c = p.B; int n = math.max(1, (int)(math.distance(a, c) / 3)); return new PanDeMur { rang = p.Rang, a = a, b = c, pas = 3, debut = (math.distance(a, c) - 3 * n) / 2, pieds = new float[n] }; }).ToArray();
            portes = lue.Portes.Select(p => { var o = new GameObject("porte " + p.Rang); objets.Add(o); var tour = Quaternion.LookRotation(new Vector3(-p.Face.x, 0, -p.Face.y)); o.transform.SetPositionAndRotation(new Vector3(p.Point.x, 0, p.Point.y) - tour * new Vector3(Ouvrages.PORTE_LARGE / 2, 0, Ouvrages.PORTE_PROFONDE / 2), tour); return new PorteDeMur { corps = new Batiment { objet = o }, nom = p.Nom, ouvrage = p.Chateau ? ClientCite.FORTERESSE : ClientCite.ENCEINTE }; }).ToArray();
            Place = new PlaceDeCombat(lue, pans, portes, Obstacles, (x, z) => 0, new PontDuSite[0], new Emprise[0]);
        }
        public void Dispose() { Place.Dispose(); Relief.hauteurs.Dispose(); foreach (var o in objets) Object.DestroyImmediate(o); }

        // Les murs, moins leurs brèches et le passage de leurs portes ; les flancs d'une porte, et ses vantaux tant qu'ils sont clos.
        IEnumerable<Emprise> Obstacles()
        {
            foreach (var p in lue.Pans)
            {
                float2 a = p.A, sens = math.normalize((float2)p.B - a); float l = math.distance(a, p.B), de = PresDUnePorte(p.A) ? FLANC : 0, vers = PresDUnePorte(p.B) ? l - FLANC : l; Emprise Mur(float x0, float x1) => new Emprise { origine = a, sens = sens, bornes = new float4(x0, 0, x1, Ouvrages.EPAISSEUR) };
                if (!percees.Contains(p.Rang)) { yield return Mur(de, vers); continue; } yield return Mur(de, l / 2 - Remparts.BRECHE / 2); yield return Mur(l / 2 + Remparts.BRECHE / 2, vers);
            }
            for (int k = 0; k < portes.Length; k++)
            {
                float2 m = portes[k].Milieu, n = portes[k].Dehors; Emprise Bout(float x0, float x1) => new Emprise { origine = m, sens = new float2(-n.y, n.x), bornes = new float4(x0, -Ouvrages.PORTE_PROFONDE / 2, x1, Ouvrages.PORTE_PROFONDE / 2) }; yield return Bout(-FLANC, -PASSAGE); yield return Bout(PASSAGE, FLANC); if (!ouvertes.Contains(k)) yield return Bout(-PASSAGE, PASSAGE);
            }
        }
        bool PresDUnePorte(Vector2 p) => lue.Portes.Any(q => Vector2.Distance(q.Point, p) < 3);

        public void Montrer(EtatDePlace etat)
        {
            foreach (var d in etat.Degats) if (d.Reste <= 0 && (d.EstUnPan ? percees : ouvertes).Add(d.Rang)) { if (d.EstUnPan) Place.Percer(d.Rang); else Place.Tourner(d.Rang); }
            foreach (int k in etat.Ouvertes) if (ouvertes.Add(k)) Place.Tourner(k);
        }

        // L'assaut joué par ses hommes, pris à ce pas.
        public MiseEnScene Jouer(BatailleLue b, int pas)
        {
            var film = new Film(b); film.AllerA(pas * (double)b.PasS); Montrer(film.Pas(film.Intervalle).Place); return new MiseEnScene(film, new HommesDeBataille(b, LeFilmTests.Gestes(), (i, rang) => HabitsDeBataille.Corps(b.Troupes[i], rang, 0, false, (uint)(i * 1000 + rang))), 1, Place, Relief) { AuPas = k => Montrer(film.Pas(k).Place) };
        }
        public Entree Par(BatailleLue b, int pas, bool breche, int rang) => Place.Entrees(b.Deroulement[pas].Place).Single(e => e.breche == breche && e.rang == rang);
    }

    // Le combat là où l'on entre : le monde joint deux troupes à travers une brèche ou une porte ; l'œil doit les y voir aux prises, et pas l'une devant le mur, l'autre derrière.
    public sealed class SeuilsTests
    {
        const float IMAGE = 1 / 20f;

        // ---------- Leurs places ----------

        // Un mur percé d'un trou de `large` mètres, épais de `epais`, vu de dessus : la ville est vers +z, la ligne est au milieu du trou, au ras de la ville.
        static Emprise[] Mur(float large, float epais) => new[] { new Emprise { origine = 0, sens = new float2(1, 0), bornes = new float4(-90, -epais, -large / 2, 0) }, new Emprise { origine = 0, sens = new float2(1, 0), bornes = new float4(large / 2, -epais, 90, 0) } };

        // Une brèche de quatorze mètres et un passage de porte : chacun a sa place, de son côté de la ligne, sans toucher ni un voisin ni une pierre, et le premier rang tient toute la ligne.
        [TestCase(14f, 1.8f, 5.4f, true)] [TestCase(14f, 1.8f, 5.4f, false)] [TestCase(3.2f, 12f, 1.15f, true)] [TestCase(3.2f, 12f, 1.15f, false)]
        public void Chacun_a_sa_place_de_son_cote_de_la_ligne(float large, float epais, float demi, bool dehors)
        {
            const int HOMMES = 233; const float ENTRE = 0.95f, ECART = 1.05f; var mur = Mur(large, epais); var sol = Ecarts.Autour(mur); float2 ligne = new float2(0, 0.3f), vers = new float2(0, dehors ? 1 : -1); var places = new float3[HOMMES]; int poses = 0; float fond; int front;
            try { front = Postes.Ranger(sol, ligne, vers, demi, ENTRE, ECART, HOMMES, (k, p) => { places[k] = p; poses++; }, out fond); } finally { sol.Rendre(); }
            Assert.AreEqual(HOMMES, poses); Assert.GreaterOrEqual(front, 2 * demi / ENTRE - 1); float profond = 0; for (int k = 0; k < HOMMES; k++)
            {
                float2 p = places[k].xy; Assert.Less(math.dot(p, vers), 0, "la place " + k + " est chez l'ennemi"); profond = math.max(profond, -math.dot(p, vers)); foreach (var m in mur) Assert.Greater(m.Distance(ligne + p), 0.35f, "la place " + k + " est dans le mur"); for (int j = 0; j < k; j++) Assert.Greater(math.distance(p, places[j].xy), 0.8f, "les places " + j + " et " + k + " se touchent");
                math.sincos(places[k].z, out float s, out float c); Assert.Greater(math.dot(new float2(s, c), vers), math.length(p) < 2 * demi ? -0.01f : -0.1f, "la place " + k + " tourne le dos à la ligne");
            }
            Assert.AreEqual(profond, fond, 1e-3f); Assert.Less(fond, dehors && epais > 5 ? 30 : 22, "ils se serrent près de la ligne"); var premiers = places.Take(front).Where(p => math.abs(p.y) < ECART).Select(p => p.x).ToList(); Assert.Less(premiers.Min(), -demi + ENTRE); Assert.Greater(premiers.Max(), demi - ENTRE);
        }

        // Nulle part où se mettre : personne n'est perdu pour autant.
        [Test] public void Sans_place_libre_ils_se_tiennent_sur_la_ligne() { var sol = Ecarts.Autour(new[] { new Emprise { origine = 0, sens = new float2(1, 0), bornes = new float4(-90, -90, 90, 90) } }); int poses = 0; try { Postes.Ranger(sol, 0, new float2(0, 1), 5, 1, 1, 12, (k, p) => { poses++; Assert.Less(math.length(p.xy), 2); }, out _); } finally { sol.Rendre(); } Assert.AreEqual(12, poses); }

        // ---------- Qui s'y bat ----------

        // L'assaut figé devant Chambéry : la troupe 11 tient la porte 2 contre la troupe 2, qui fuit au pas 68, et y reste jusqu'à ce que son capitaine l'envoie ailleurs, au pas 73 ; la troupe 17 tient
        // la brèche du pan 9 contre la 9 et la 5, jusqu'à ce qu'elle cède. Un intervalle prend l'attitude du pas qui le finit.
        [TestCase(false, 2, 11, 2, 61, 66, 71)] [TestCase(true, 9, 17, 9, 74, 77, 77)] public void La_meme_troupe_garde_l_ouverture_d_un_pas_a_l_autre(bool breche, int rang, int garde, int assaille, int de, int a, int fin)
        {
            var b = ClientBatailleTests.Assaut; using (var nue = new PlaceNue(b))
            {
                var film = new Film(b); var assaillant = b.Troupes.Select(t => b.Camps[t.Camp].Assaillant).ToArray(); var suivis = new Seuils(film, nue.Place, assaillant); for (int k = 0; k <= fin; k++)
                {
                    suivis.Preparer(k); if (k < de) continue; var g = suivis.De(garde); Assert.IsNotNull(g, "au pas " + k + ", nul ne garde l'ouverture"); Assert.AreEqual((breche, rang, garde), (g.Entree.breche, g.Entree.rang, g.Garde)); if (k > a) { Assert.IsNull(suivis.De(assaille), "au pas " + k + ", elle a fui"); continue; } Assert.AreSame(g, suivis.De(assaille), "au pas " + k); Assert.AreEqual(0, suivis.Rang(assaille, out _));
                    foreach (int i in g.Dehors) Assert.IsTrue(assaillant[i]); foreach (float part in new[] { 0f, 0.5f, 1f }) Assert.LessOrEqual(math.abs(g.Recul(part)), 2.4f + 1e-3f);
                }
                // Un film pris en route dit la même chose que celui qu'on a suivi, et revenir en arrière ne change rien à ce qui s'est passé.
                var pris = new Seuils(film, nue.Place, assaillant); pris.Preparer(a); string Dit(Seuils s, int k) => string.Join(" ", Enumerable.Range(0, b.Troupes.Length).Select(i => s.Alors(i, k) is Seuil q ? i + ":" + q.Entree.breche + q.Entree.rang : "")); for (int k = 0; k <= a; k++) Assert.AreEqual(Dit(suivis, k), Dit(pris, k), "au pas " + k);
                string avant = Dit(pris, de); pris.Preparer(de); Assert.AreEqual(avant, Dit(pris, de)); Assert.IsNull(pris.Alors(garde, a), "ce qui n'est pas encore arrivé");
            }
        }

        static IEnumerable<TestCaseData> Combats() { yield return new TestCaseData(false, 2, 11, 2, 60, 66).SetName("{m}(une porte brisée)"); yield return new TestCaseData(true, 9, 17, 9, 72, 77).SetName("{m}(une brèche)"); }

        [TestCaseSource(nameof(Combats))] public void On_se_bat_dans_l_ouverture_homme_contre_homme(bool breche, int rang, int garde, int assaille, int de, int a)
        {
            var b = ClientBatailleTests.Assaut; using (var nue = new PlaceNue(b)) using (var s = nue.Jouer(b, de))
            {
                while (s.Film.Temps < a * (double)b.PasS) s.Avancer(IMAGE); var e = nue.Par(b, a, breche, rang); var tous = s.Hommes.Tous;
                // Qui a un ennemi à portée de sa lame, à moins de cinq mètres de la ligne.
                int Aux_prises(int troupe) => tous.Count(h => h.troupe == troupe && h.etat == EtatDHomme.EnRang && h.adversaire >= 0 && math.distance(h.ou, tous[h.adversaire].ou) < 2.2f && math.distance(h.ou, e.ligne) < e.demi + 5);
                int gardent = Aux_prises(garde), entrent = Aux_prises(assaille); Assert.GreaterOrEqual(gardent, 8, "ceux qui gardent l'ouverture"); Assert.GreaterOrEqual(entrent, 8, "ceux qui veulent entrer");

                // La souris montre qui l'on voit : un homme du premier rang, vu d'en haut, est de sa troupe, où que le monde mette le milieu de celle-ci.
                foreach (int troupe in new[] { garde, assaille }) { int montres = 0; for (int p = 0; p < 6; p++) { var h = tous[s.Hommes.Homme(troupe, p)]; float3 vise = new float3(h.ou.x, h.hauteur + 1, h.ou.y), oeil = vise + new float3(6, 40, 4); int m = s.Hommes.Sous(oeil, math.normalize(vise - oeil), (x, z) => 0, _ => true, 1e3f); if (m >= 0 && tous[m].troupe == troupe) montres++; } Assert.GreaterOrEqual(montres, 5, "la troupe " + troupe); Assert.Less(math.distance(s.Hommes.Milieu(troupe), e.ligne), 14, "le milieu de ses hommes"); }
                Assert.AreEqual(-1, s.Hommes.Sous(new float3(0, 40, 0), new float3(0, 1, 0), (x, z) => 0, _ => true, 1e3f), "le ciel ne montre personne"); var un = tous[s.Hommes.Homme(garde, 0)]; Assert.AreEqual(-1, s.Hommes.Sous(new float3(un.ou.x, 41, un.ou.y), new float3(0, -1, 0), (x, z) => 0, _ => true, 20), "un toit cache ceux qui sont dessous");
            }
        }

        // ---------- Les échelles et les escaliers ----------

        // Le monde compte les premiers passés dès que les échelles touchent le mur, quand à l'écran ils sont encore à terre : ils n'entrent que par une échelle, et nul ne les attend contre la pierre.
        [TestCase(1, 12, 51)] [TestCase(3, 12, 50)] public void On_n_entre_que_par_les_echelles(int troupe, int pan, int pas)
        {
            const int DUREE = 20; var b = ClientBatailleTests.Assaut; Assert.AreEqual((0, 7), (b.Deroulement[pas].Troupes[troupe].Echelles, b.Deroulement[pas + 1].Troupes[troupe].Echelles)); using (var nue = new PlaceNue(b)) using (var s = nue.Jouer(b, pas))
            {
                var h = s.Hommes; var r = nue.Place.Ronde(pan); var montes = new HashSet<int>(); var egares = new HashSet<int>(); var entres = new HashSet<int>(); while (s.Film.Temps < (pas + DUREE) * (double)b.PasS)
                {
                    s.Avancer(IMAGE); var t = h.Troupes[troupe]; for (int p = 0; p < h.Debout(troupe); p++)
                    {
                        int k = h.Homme(troupe, p); var un = h.Tous[k]; if (un.niveau == Niveau.Rampe && nue.Place.Rampe(un.appui).genre == GenreDeRampe.Echelle) montes.Add(k); float2 q = r.Vers(un.ou); if (un.niveau != Niveau.Sol || q.x < r.debut || q.x > r.fin) continue; if (q.y > Ouvrages.EPAISSEUR) { entres.Add(k); Assert.IsTrue(montes.Contains(k), "à " + s.Film.Temps.ToString("0.0") + " s, l'homme " + p + " est derrière le mur sans être monté à une échelle"); }
                        else if (q.y > -1.2f && Enumerable.Range(t.premiere, t.dressees).Min(l => math.distance(nue.Place.Rampe(l).pied, un.ou)) > 4) egares.Add(k);
                    }
                }
                Assert.IsEmpty(egares, egares.Count + " hommes attendent contre le mur, loin des échelles"); Assert.Greater(entres.Count, 20, "presque personne n'est entré");
            }
        }


        // Le capitaine envoie dans les rues ceux qui tenaient un mur : la troupe 11 quitte le pan 8 au pas 1, la troupe 13 le pan 21 au pas 61. Tous descendent, chacun par un escalier, sans sauter.
        [TestCase(11, 8, 1)] [TestCase(13, 21, 61)] public void Une_troupe_descend_de_son_mur(int troupe, int pan, int pas)
        {
            const float EN_BAS = 75; var b = ClientBatailleTests.Assaut; Assert.AreEqual((LieuDeTroupe.Mur, pan), (b.Deroulement[pas - 1].Troupes[troupe].Lieu, b.Deroulement[pas - 1].Troupes[troupe].Pan)); Assert.AreEqual(LieuDeTroupe.Dedans, b.Deroulement[pas].Troupes[troupe].Lieu); using (var nue = new PlaceNue(b)) using (var s = nue.Jouer(b, pas - 1))
            {
                var h = s.Hommes; var eux = Enumerable.Range(0, h.Debout(troupe)).Select(p => h.Homme(troupe, p)).ToList(); Assert.Greater(eux.Count(k => h.Tous[k].niveau == Niveau.Ronde), eux.Count / 2, "personne n'est sur le mur"); var descendus = new HashSet<int>(); var avant = eux.ToDictionary(k => k, k => h.Tous[k].hauteur);
                for (float t = 0; t < EN_BAS; t += IMAGE)
                {
                    s.Avancer(IMAGE); foreach (int k in eux) { var un = h.Tous[k]; if (un.niveau == Niveau.Rampe && nue.Place.Rampe(un.appui).genre == GenreDeRampe.Escalier) descendus.Add(k); if (un.etat == EtatDHomme.EnRang) Assert.Less(math.abs(un.hauteur - avant[k]), 0.6f, "il saute"); avant[k] = un.hauteur; }
                }
                var restent = eux.Where(k => h.Tous[k].etat == EtatDHomme.EnRang && h.Tous[k].niveau != Niveau.Sol).ToList(); Assert.IsEmpty(restent, restent.Count + " sur " + eux.Count + " sont encore en haut après " + EN_BAS + " s"); Assert.Greater(descendus.Count, eux.Count / 2, "ils ne sont pas passés par les escaliers");
            }
        }

        // Une brèche s'ouvre, et le capitaine y envoie ceux qui allaient au mur : une échelle de neuf mètres ne les suit pas à travers la ville.
        [Test] public void Une_troupe_detournee_du_mur_lache_ses_echelles()
        {
            const int GRIMPE = 0, PAS = 20; var b = ClientBatailleTests.Assaut; using (var nue = new PlaceNue(b)) using (var s = nue.Jouer(b, PAS))
            {
                bool Porte(int i) => s.Assaut.AuxEchelles(i, s.Vues[i]); int BELIER = Enumerable.Range(0, b.Troupes.Length).First(i => s.Assaut.OrdreDe(i, PAS)?.Ordre == OrdreDeTroupe.ENFONCER); Assert.IsTrue(Porte(GRIMPE)); Assert.IsFalse(Porte(BELIER), "le bélier a pris des échelles");
                s.Film.Ajouter(Array.Empty<PasDeBataille>(), null, s.Film.Ordres.Append(new OrdreInscrit { Pas = PAS, Troupe = GRIMPE, Ordre = OrdreDeTroupe.AVANCER, Vers = new Vector2(48, -187) }).ToArray()); s.Avancer(IMAGE); Assert.IsFalse(Porte(GRIMPE), "elle les emporte à la brèche");
            }
        }

        // Un chemin de ronde n'a pas la largeur d'un homme couché : ceux qui y tombent s'y couchent en long, et rien d'eux ne dépasse du parapet. De même ceux qui y étaient tombés avant qu'on arrive.
        [TestCase(40, 75)] [TestCase(90, 90)] public void Les_morts_d_un_mur_s_y_couchent_en_long(int de, int a)
        {
            var b = ClientBatailleTests.Assaut; int vus = 0; using (var nue = new PlaceNue(b)) using (var s = nue.Jouer(b, de))
            {
                while (s.Film.Temps < a * (double)b.PasS) s.Avancer(IMAGE); foreach (var h in s.Hommes.Tous.ToArray().Where(h => h.etat == EtatDHomme.Tombe && h.niveau == Niveau.Ronde && (h.depuis > 2 || de == a)))
                {
                    var r = nue.Place.Ronde(h.appui); vus++; math.sincos(h.cap, out float x, out float y); Assert.Greater(math.abs(math.dot(new float2(x, y), r.sens)), 0.97f, "il est en travers du mur " + h.appui); float z = r.Vers(h.ou).y; Assert.That(z, Is.InRange(0.9f, 1.4f), "il est trop près d'un bord");
                }
            }
            Assert.Greater(vus, 10, "presque personne n'est tombé sur un mur");
        }

        // ---------- Ceux qui attendent ----------

        // Celles qui attendent leur tour sont derrière celle qui s'y bat : leurs hommes ne se mêlent pas aux siens.
        [Test] public void Les_autres_attendent_derriere()
        {
            var b = ClientBatailleTests.Assaut; int vus = 0; using (var nue = new PlaceNue(b)) using (var s = nue.Jouer(b, 70))
            {
                var assaillant = b.Troupes.Select(t => b.Camps[t.Camp].Assaillant).ToArray(); var film = new Film(b); var seuils = new Seuils(film, nue.Place, assaillant); while (s.Film.Temps < 90 * (double)b.PasS)
                {
                    int k = s.Film.Intervalle; while (s.Film.Intervalle == k && s.Film.Temps < 90 * (double)b.PasS) s.Avancer(IMAGE); seuils.Preparer(k); for (int i = 0; i < assaillant.Length; i++)
                    {
                        if (seuils.Rang(i, out var q) < 1) continue; vus++; int premiere = q.Dehors[0]; float Recule(int troupe) => math.dot(q.Entree.ligne - s.Hommes.Milieu(troupe), q.Entree.vers); Assert.Greater(Recule(i), Recule(premiere) + 3, "au pas " + k + ", la troupe " + i + " passe devant la " + premiere);
                    }
                }
            }
            Assert.Greater(vus, 2, "personne n'attend : la preuve ne prouve rien");
        }
    }
}
