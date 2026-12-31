using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Bataille.Tests
{
    // Les pièces de l'écran, avec les noms les plus longs et les nombres les plus grands qu'une bataille puisse leur donner : rien ne déborde, chaque commande dit ce qu'elle fait, et ce
    // qu'elles écrivent est ce qu'on leur a compté.
    public sealed class PiecesDeLEcranTests
    {
        GameObject toile;
        [SetUp] public void Tendre() { toile = new GameObject("Toile", typeof(RectTransform), typeof(Canvas)); ((RectTransform)toile.transform).sizeDelta = EcranDuPays.REFERENCE; }
        [TearDown] public void Ranger() => Object.DestroyImmediate(toile);

        static readonly CampMontre COURT = new CampMontre { Nom = "Savoie", Couleur = Color.red, Hommes = 932, AuDepart = 1500, Morts = 117, Blesses = 175, Fuyards = 276 }, LONG = new CampMontre { Nom = "Archevêché de Salzbourg et ses dépendances", Couleur = Color.blue, Hommes = 38450, AuDepart = 48000, Morts = 10255, Blesses = 12044, Fuyards = 11060 };
        void Juger() => Assert.That(DefautsDeLEcran.Tous(toile.transform, "grande-12", "puissance-20"), Is.Empty);
        void JugerLesTextes() { Canvas.ForceUpdateCanvases(); Assert.IsNotEmpty(Ecrits); Assert.That(DefautsDeLEcran.Debordent(toile.transform), Is.Empty); }
        IEnumerable<string> Ecrits => DefautsDeLEcran.Textes(toile.transform).Select(t => t.text);
        Button Commande(string nom) => toile.GetComponentsInChildren<Button>(false).Single(b => b.name == nom);

        [Test] public void Le_rapport_des_forces_dit_les_debout_les_morts_et_le_jour_qui_reste()
        {
            foreach (bool assaut in new[] { false, true }) { var b = new BalanceDesForces(toile.transform, assaut); b.Poser(LONG, COURT); b.Afficher(5400, false); JugerLesTextes(); foreach (string s in new[] { TexteDuMonde.Nombre(38450), TexteDuMonde.Nombre(10255), "932", "117", "Savoie", "1 h 30" }) CollectionAssert.Contains(Ecrits, s); b.Afficher(5400, true); CollectionAssert.Contains(Ecrits, "En pause"); JugerLesTextes(); Object.DestroyImmediate(b.Cadre.gameObject); }
        }

        // Vingt fanions au même endroit, sur le signe du mur qu'ils gardent : aucun n'en couvre un autre, ni le signe, et celui que rien ne gêne ne bouge pas.
        [Test] public void Un_fanion_ne_couvre_ni_un_autre_ni_le_signe_du_mur()
        {
            var signe = new Rect(484, 300, 32, 32); var pris = new List<Rect> { signe, new Rect(484, 420, 32, 32) }; for (int k = 0; k < 20; k++) { var pied = new Vector2(500 + k % 3, 310 - k); float monte = FanionsDeBataille.Monter(pied, pris); var r = new Rect(pied.x - 33, pied.y + monte, 66, 26); Assert.GreaterOrEqual(monte, 0); foreach (var q in pris) Assert.IsFalse(q.Overlaps(r), "le fanion " + k + " en couvre un autre, ou un signe"); pris.Add(r); }
            Assert.AreEqual(0, FanionsDeBataille.Monter(new Vector2(600, 310), new List<Rect> { signe })); Assert.AreEqual(0, FanionsDeBataille.Monter(new Vector2(500, 340), new List<Rect> { signe }));
        }

        [Test] public void Les_ordres_se_refusent_en_disant_pourquoi()
        {
            var main = toile.AddComponent<MainDeBataille>(); int confies = 0; var b = new BarreDesOrdres(toile.transform, main, () => confies++, 0); b.Afficher(true, null); Juger(); Assert.IsFalse(Commande(BarreDesOrdres.HALTE).interactable, "personne n'est choisi"); Assert.IsTrue(Commande(BarreDesOrdres.TOUTES).interactable);
            Commande(BarreDesOrdres.CONFIER).onClick.Invoke(); Assert.AreEqual(1, confies); b.Afficher(false, null); Juger(); Assert.IsTrue(Commande(BarreDesOrdres.REPRENDRE).interactable, "on reprend la main quand on veut"); StringAssert.Contains("capitaine", Commande(BarreDesOrdres.CHARGER).GetComponent<Infobulle>().Phrase); b.Afficher(true, "La bataille est finie."); Assert.IsFalse(Commande(BarreDesOrdres.CONFIER).interactable); b.Remesurer(); Juger();
        }

        [Test] public void Le_temps_se_mene_par_ses_boutons()
        {
            var b = ClientBatailleTests.RaseCampagne; var film = new Film(b); var m = new Meneur(new BatailleLue { Etat = BatailleLue.EN_COURS, PasS = b.PasS }, film, _ => null, film.Avancer); int cartes = 0, menus = 0; var t = new TempsDeBataille(toile.transform, m, () => cartes++, () => menus++); t.Afficher(); Assert.That(EcranDuPays.CommandesMuettes(toile.transform), Is.Empty); Assert.That(DefautsDeLEcran.SansIcone(toile.transform), Is.Empty);
            Commande(TempsDeBataille.PAUSE).onClick.Invoke(); Assert.IsFalse(m.EnPause); Commande("Allure 4").onClick.Invoke(); Assert.AreEqual(Meneur.VITESSES[3], m.Vitesse); Commande(TempsDeBataille.CARTE).onClick.Invoke(); Commande(TempsDeBataille.MENU).onClick.Invoke(); Assert.AreEqual((1, 1), (cartes, menus));
        }

        [Test] public void Les_avis_se_comptent_et_s_effacent()
        {
            var vus = new List<Vector2>(); var a = new AvisDeBataille(toile.transform, vus.Add); for (int k = 0; k < 3; k++) a.Dire("Tireurs ennemis en déroute", "Bataille/deroute", Ton.Bon, new Vector2(k, 0), 100 + k); Assert.AreEqual(new[] { "Tireurs ennemis en déroute  × 3" }, a.Dits.ToArray()); a.Dire("Tireurs ennemis en déroute", "Bataille/deroute", Ton.Bon, Vector2.zero, 200); Assert.AreEqual(2, a.Dits.Count(), "bien plus tard, c'en est un autre");
            for (int k = 0; k < 20; k++) a.Dire("Piétons au choc", "Bataille/charger", Ton.Mauvais, new Vector2(7, k), 300 + 50 * k); Assert.AreEqual(7, a.Dits.Count(), "les plus vieux s'en vont"); a.Vieillir(1); Juger(); toile.GetComponentsInChildren<Button>(false).First().onClick.Invoke(); Assert.AreEqual(new[] { new Vector2(7, 19) }, vus.ToArray()); a.Vieillir(60); Assert.IsEmpty(a.Dits);
        }

        // Le plus long de ce que le monde peut faire dire à une troupe, et son compte à deux chiffres, tiennent sur leur ligne.
        [Test] public void Tout_ce_qui_arrive_a_une_troupe_tient_sur_sa_ligne()
        {
            var troupes = new[] { new TroupeDeBataille { Arme = ArmeDeTroupe.Cavaliers } }; var genres = typeof(FaitDeBataille).GetFields().Where(c => c.IsLiteral).Select(c => (string)c.GetRawConstantValue()).ToList(); int dits = 0;
            foreach (string genre in genres) foreach (var mot in new[] { MotsDeBataille.Fait(new FaitDeBataille(genre, 0, -1, 0), troupes, false), MotsDeBataille.DeLaPlace(new FaitDeBataille(genre, -1, 0, 0), true) }) if (mot is (string dit, string icone, Ton ton)) { var a = new AvisDeBataille(toile.transform, _ => { }); for (int k = 0; k < 12; k++) a.Dire(dit, icone, ton, Vector2.zero, 0); StringAssert.EndsWith("× 12", a.Dits.Single()); Juger(); dits++; } Assert.GreaterOrEqual(dits, genres.Count, "chaque fait se dit au moins d'une façon");
        }

        [Test] public void La_fin_dit_le_bilan_du_monde_et_rend_la_carte()
        {
            int cartes = 0, champs = 0; var f = new FinDeBataille(toile.transform, "Défaite", "Bataille/defaite", Ton.Mauvais, "Vos hommes se sont retirés.", LONG, COURT, () => cartes++, () => champs++); f.Remesurer(); Juger(); foreach (int n in new[] { 38450, 10255, 12044, 11060, 932, 117, 175, 276 }) CollectionAssert.Contains(Ecrits, TexteDuMonde.Nombre(n)); Commande(FinDeBataille.CARTE).onClick.Invoke(); Commande(FinDeBataille.REGARDER).onClick.Invoke(); Assert.AreEqual((1, 1), (cartes, champs));
            f.Montree = false; Assert.IsEmpty(DefautsDeLEcran.Textes(toile.transform));
        }
    }
}
