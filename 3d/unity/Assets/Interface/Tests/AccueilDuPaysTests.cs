using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace Forge.Interface.Tests
{
    // L'accueil : choisir son pays sur la carte ou parmi les départs conseillés, lire sa fiche, « Commencer ».
    // La partie, les terres de la carte et les habitants sont servis par des lecteurs témoins, à la forme du service.
    public sealed class AccueilDuPaysTests
    {
        const string RAISON_PARIS = "la ville de Paris n'est pas encore bâtie en 3D ; seule Biskra l'est";
        static readonly DateDuMonde Jour = new DateDuMonde(1400, 1);
        static FicheJouable Fiche(string id, string maison, string sorte, string pays, string nomDuPays, string siege, long cell, VilleJouable ville, params (string id, string nom)[] regne)
            => new FicheJouable(id, maison, sorte, 4, new IdentiteDePays(pays, nomDuPays),
                (regne.Length == 0 ? new[] { (pays, nomDuPays) } : regne).Select(r => new IdentiteDePays(r.Item1, r.Item2)), new SiegeJouable(siege, siege, cell), null, ville);
        static readonly FicheJouable Zab = Fiche("seigneurie-6", "Banou Mozni", "seigneurie", "seigneurie-6", "Émirat du Zab", "Biskra", 10103,
            new VilleJouable(true, "3d/unity/Assets/ForgeLocal3D/Desert/Scenes/Forge_Desert_Ville_ksar_des_sept_puits.unity", null));
        static readonly FicheJouable Bar = Fiche("seigneurie-1", "Bar", "seigneurie", "seigneurie-1", "Duché de Bar", "Bar-le-Duc", 10340,
            new VilleJouable(false, null, "la ville de Bar-le-Duc n'est pas encore bâtie en 3D ; seule Biskra l'est"));
        static readonly FicheJouable Valois = Fiche("grande-3", "Valois", "grande maison", "puissance-2", "France", "Paris", 10200, new VilleJouable(false, null, RAISON_PARIS));
        static readonly FicheJouable Luxembourg = Fiche("grande-9", "Luxembourg", "grande maison", "puissance-10", "Bohême", "Prague", 10500,
            new VilleJouable(false, null, "la ville de Prague n'est pas encore bâtie en 3D ; seule Biskra l'est"),
            ("puissance-9", "Saint-Empire"), ("puissance-10", "Bohême"), ("puissance-11", "Hongrie"));
        // Les terres de la carte : 200 en France, 500 en Bohême, 501 au Saint-Empire, 700 à Venise (une république), 900 sans maître.
        // Le monde sert les habitants de chaque pays seul : ils ne valent pas ceux de la maison, que `/pays` sert avec ses vassaux.
        static readonly TerresDeLaCarte Terres = new TerresDeLaCarte(0, Jour, new[] {
                new PaysDeLaCarte("puissance-10", "Bohême", new IdentiteDeMaison("grande-9", "Luxembourg")),
                new PaysDeLaCarte("puissance-2", "France", new IdentiteDeMaison("grande-3", "Valois")),
                new PaysDeLaCarte("puissance-20", "Venise", new IdentiteDeMaison("institution-15", "République de Venise")),
                new PaysDeLaCarte("puissance-9", "Saint-Empire", new IdentiteDeMaison("grande-9", "Luxembourg")) },
            new[] { new TerreLue(200, "grande-3", "puissance-2", "grande-3"), new TerreLue(500, "grande-9", "puissance-10", "grande-9"),
                new TerreLue(501, "grande-29", "puissance-9", "grande-9"), new TerreLue(700, "institution-15", "puissance-20", "institution-15"), new TerreLue(900, null, null) },
            new Dictionary<string, long> { ["puissance-2"] = 4800000, ["puissance-10"] = 1500000, ["puissance-9"] = 2500000, ["puissance-20"] = 150000 });
        // La maison de Wittelsbach-Straubing règne sur deux pays : le Hainaut (cellule 300) et la Hollande (cellule 301).
        static readonly FicheJouable Wittelsbach = Fiche("grande-44", "Wittelsbach-Straubing", "grande maison", "puissance-60", "Hainaut", "Straubing", 10600,
            new VilleJouable(false, null, "la ville de Straubing n'est pas encore bâtie en 3D ; seule Biskra l'est"), ("puissance-60", "Hainaut"), ("puissance-59", "Hollande"));
        static TerresDeLaCarte TerresDeWittelsbach(IDictionary<string, long> habitants = null) => new TerresDeLaCarte(0, Jour, new[] {
                new PaysDeLaCarte("puissance-60", "Hainaut", new IdentiteDeMaison("grande-44", "Wittelsbach-Straubing")),
                new PaysDeLaCarte("puissance-59", "Hollande", new IdentiteDeMaison("grande-44", "Wittelsbach-Straubing")) },
            new[] { new TerreLue(300, "plausible-1", "puissance-60", "grande-44"), new TerreLue(301, "plausible-2", "puissance-59", "grande-44") }, habitants);

        GameObject toile; AccueilDuPays accueil; LecturePartie partie;
        readonly List<string> choix = new List<string>(); RecuIntention reponse; string maisonServie;
        readonly List<string> lectures = new List<string>();

        [SetUp] public void Ouvrir()
        {
            choix.Clear(); lectures.Clear(); reponse = RecuIntention.AccepteeAu(1); maisonServie = null;
            toile = new GameObject("Toile témoin", typeof(RectTransform), typeof(Canvas));
            partie = new LecturePartie(() => Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(0, Jour, 0, new CelluleDuMonde[0]), maisonServie)), _ => null,
                () => Lecture<JouablesLus>.De(new JouablesLus(0, Jour, new[] { Bar, Zab, Valois, Luxembourg })),
                id => { lock (choix) choix.Add(id); return reponse; });
            accueil = new AccueilDuPays(toile.transform, () => partie, () => Terres, Habitants);
        }
        [TearDown] public void Fermer() => Object.DestroyImmediate(toile);

        Lecture<TerresDuPays> Habitants(string id)
        {
            lock (lectures) lectures.Add(id);
            return Maison(id, id == "grande-3" ? 9876543 : 12345, id == "grande-9" ? new[] { "grande-29" } : new string[0]);
        }
        // Ce que `/pays` sert d'une maison : ses habitants, ceux de ses vassaux compris, et la liste de ses vassaux.
        static Lecture<TerresDuPays> Maison(string id, long habitants, params string[] vassaux)
            => Lecture<TerresDuPays>.De(new TerresDuPays(id, 0, Jour, null, vassaux, vassaux, new[] { new LieuDuPays(7, 0) }, new LieuDuPays[0],
                1, habitants, 12, 0, 0, 0, null, "grenier absent", new BatimentDuPays[0]));
        // Un accueil neuf, sur les départs et les terres du cas ; l'ancien quitte la toile.
        void Rebatir(Func<TerresDeLaCarte> terres, Func<string, Lecture<TerresDuPays>> habitantsDeMaison, params FicheJouable[] fiches)
        {
            Object.DestroyImmediate(accueil.Panneau.gameObject);
            partie = new LecturePartie(() => Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(0, Jour, 0, new CelluleDuMonde[0]), maisonServie)), _ => null,
                () => Lecture<JouablesLus>.De(new JouablesLus(0, Jour, fiches)), id => reponse);
            accueil = new AccueilDuPays(toile.transform, () => partie, terres, habitantsDeMaison);
        }
        void Afficher()
        {
            accueil.Afficher();
            var fin = DateTime.UtcNow.AddSeconds(5); while (accueil.LectureEnVol && DateTime.UtcNow < fin) Thread.Sleep(5);
            Assert.That(accueil.LectureEnVol, Is.False, "les habitants sont encore en lecture"); accueil.Afficher();
        }
        async Task Lu() { await partie.Actualiser(); Afficher(); }
        Button Bouton(string nom) => JugesDeLEcran.Commande(toile.transform, nom);
        static string N(long n) => TexteDuMonde.Nombre(n);
        static string Fiche(params string[] lignes) => string.Join("\n", lignes);

        [Test] public async Task Sans_ville_batie_rien_n_est_choisi_d_avance_et_Commencer_dit_ce_qui_manque()
        {
            Rebatir(() => Terres, Habitants, Bar, Valois); await Lu();
            Assert.That(accueil.Ouvert && accueil.Panneau.gameObject.activeSelf, Is.True); Assert.That(accueil.Panneau.name, Is.EqualTo("Choisissez votre pays"));
            Assert.That((accueil.Montree, accueil.TexteDuNom, accueil.TexteDeLaFiche, accueil.TexteDeLEtat), Is.EqualTo(((FicheJouable)null, AccueilDuPays.AUCUN, "", "")));
            Assert.That(accueil.Commencer.interactable, Is.False); Assert.That(accueil.PhraseDeCommencer, Does.StartWith(AccueilDuPays.COMMENCER + "\n" + AccueilDuPays.SANS_PAYS)); Assert.That(Bouton(AccueilDuPays.COMMENCER), Is.SameAs(accueil.Commencer));
            await accueil.Lancer(); Assert.That(choix, Is.Empty, "rien ne part sans pays");
        }

        // Un clic suffit pour jouer : le premier départ dont la ville est bâtie est pris d'avance ; le joueur en change d'un clic, et une relecture du monde ne le lui rend pas.
        [Test] public async Task Le_premier_depart_a_la_ville_batie_est_pris_d_avance()
        {
            Afficher(); Assert.That(accueil.Montree, Is.Null, "un pays pris avant toute lecture"); await Lu(); Assert.That(accueil.Montree.Id, Is.EqualTo("seigneurie-6")); Assert.That(accueil.Commencer.interactable, Is.True); Assert.That(choix, Is.Empty, "un pays pris d'avance est déjà envoyé");
            Bouton("Duché de Bar").onClick.Invoke(); Afficher(); Assert.That(accueil.Montree.Id, Is.EqualTo("seigneurie-1")); await Lu(); Assert.That(accueil.Montree.Id, Is.EqualTo("seigneurie-1"));
        }

        [Test] public async Task La_fiche_de_la_France_dit_ses_habitants_son_siege_et_sa_ville()
        {
            await Lu(); lectures.Clear(); accueil.Designer(200); Afficher();
            Assert.That(accueil.TexteDuNom, Is.EqualTo("France")); Assert.That(accueil.Montree.Id, Is.EqualTo("grande-3")); Assert.That(JugesDeLEcran.Montre(toile.transform, "Maison de Valois"), Is.True);
            Assert.That(accueil.TexteDeLaFiche, Is.EqualTo(Fiche("Habitants du pays : " + N(4800000), "Siège : Paris", "Suzerain : aucun", "Ville : pas encore")));
            Assert.That(toile.GetComponentsInChildren<Infobulle>().Select(i => i.Phrase), Has.Some.EqualTo("Ville\nLa ville de Paris n'est pas encore bâtie en 3D ; seule Biskra l'est."), "la raison servie ne se lit pas au survol");
            JugesDeLEcran.Juger(toile.transform, "grande-3", "puissance-2");
            Assert.That(lectures, Is.EqualTo(new[] { "grande-3" }), "les habitants se lisent une fois, pour la maison du pays");
            Afficher(); Assert.That(lectures.Count, Is.EqualTo(1), "relus sans changer de pays");
            Assert.That(accueil.Commencer.interactable, Is.True); Assert.That(accueil.PhraseDeCommencer, Is.EqualTo("Commencer\nVous jouez France.\nTouche Entrée"));
            accueil.Prendre(Zab); Afficher(); Assert.That(accueil.TexteDuNom, Is.EqualTo("Émirat du Zab")); Assert.That(accueil.TexteDeLaFiche, Does.EndWith("\nVille : " + AccueilDuPays.BATIE));
        }

        [Test] public async Task Un_clic_sur_la_Boheme_ouvre_la_fiche_de_la_Boheme_maison_Luxembourg()
        {
            await Lu(); accueil.Designer(500); Afficher();
            Assert.That(accueil.TexteDuNom, Is.EqualTo("Bohême")); Assert.That(accueil.Montree.Id, Is.EqualTo("grande-9")); Assert.That(JugesDeLEcran.Montre(toile.transform, "Maison de Luxembourg"), Is.True);
            Assert.That(accueil.TexteDeLaFiche, Is.EqualTo(Fiche("Habitants du pays : " + N(1500000), "Avec ses vassaux : " + N(12345), "Règne aussi sur : Saint-Empire, Hongrie", "Siège : Prague", "Suzerain : aucun", "Ville : pas encore")));
            accueil.Designer(501); Assert.That(accueil.TexteDuNom, Is.EqualTo("Bohême"), "le nom se dit écrit avant de l'être"); Afficher();
            Assert.That(accueil.TexteDuNom, Is.EqualTo("Saint-Empire"), "une terre d'un vassal se lit au pays où elle est"); Assert.That(accueil.Montree.Id, Is.EqualTo("grande-9"));
            Assert.That(accueil.TexteDeLaFiche, Does.StartWith(Fiche("Habitants du pays : " + N(2500000), "Avec ses vassaux : " + N(12345), "Règne aussi sur : Bohême, Hongrie")));
            accueil.Designer(900); Afficher(); Assert.That(accueil.TexteDuNom, Is.EqualTo("Saint-Empire"), "une terre sans pays ne change pas le pays montré");
            JugesDeLEcran.Juger(toile.transform, "grande-9", "puissance-9", "puissance-10");
        }

        // Une maison qui règne sur deux pays : chaque fiche dit les habitants de son pays seul, puis ceux de la maison avec ses vassaux.
        [Test] public async Task Une_maison_qui_regne_sur_deux_pays_dit_les_habitants_de_chaque_pays_puis_ceux_de_la_maison()
        {
            var terres = TerresDeWittelsbach(new Dictionary<string, long> { ["puissance-60"] = 250000, ["puissance-59"] = 300000 });
            Rebatir(() => terres, id => Maison(id, 900000, "plausible-1", "plausible-2"), Wittelsbach); await Lu();
            accueil.Designer(300); Afficher(); Assert.That(accueil.TexteDuNom, Is.EqualTo("Hainaut"));
            Assert.That(accueil.TexteDeLaFiche, Does.StartWith(Fiche("Habitants du pays : " + N(250000), "Avec ses vassaux : " + N(900000), "Règne aussi sur : Hollande", "Siège : Straubing")));
            accueil.Designer(301); Afficher(); Assert.That(accueil.TexteDuNom, Is.EqualTo("Hollande"));
            Assert.That(accueil.TexteDeLaFiche, Does.StartWith(Fiche("Habitants du pays : " + N(300000), "Avec ses vassaux : " + N(900000), "Règne aussi sur : Hainaut")));
            JugesDeLEcran.Juger(toile.transform, "grande-44", "puissance-60", "puissance-59");
        }

        [Test] public async Task Les_terres_non_lues_ou_un_pays_non_servi_disent_leur_etat_sans_chiffre()
        {
            Rebatir(() => null, id => Maison(id, 900000, "plausible-1"), Wittelsbach); await Lu(); accueil.Prendre(Wittelsbach); Afficher();
            Assert.That(accueil.TexteDeLaFiche, Does.StartWith(Fiche("Habitants du pays : en lecture…", "Avec ses vassaux : " + N(900000))));
            var sansHabitants = TerresDeWittelsbach(); Rebatir(() => sansHabitants, id => Maison(id, 900000, "plausible-1"), Wittelsbach); await Lu(); accueil.Designer(300); Afficher();
            Assert.That(accueil.TexteDeLaFiche, Does.StartWith(Fiche("Habitants du pays : " + MotsDuPays.ABSENTE, "Avec ses vassaux : " + N(900000))));
            // Un pays que le monde ne propose pas porte la même ligne, d'après `/terres`, sans en passer par `/pays`.
            var venise = new TerresDeLaCarte(0, Jour, new[] { new PaysDeLaCarte("puissance-20", "Venise", new IdentiteDeMaison("institution-15", "République de Venise")) }, new[] { new TerreLue(700, "institution-15", "puissance-20", "institution-15") });
            Rebatir(() => venise, Habitants, Wittelsbach); accueil.Designer(700); Afficher(); Assert.That(accueil.TexteDeLaFiche, Is.EqualTo("Habitants du pays : " + MotsDuPays.ABSENTE));
        }

        [Test] public async Task La_maison_dit_son_etat_de_lecture_et_sans_vassal_ne_parle_pas_de_vassaux()
        {
            var terres = TerresDeWittelsbach(new Dictionary<string, long> { ["puissance-60"] = 1, ["puissance-59"] = 0 });
            Rebatir(() => terres, id => Maison(id, 40000), Wittelsbach); await partie.Actualiser(); accueil.Designer(300); accueil.Afficher();
            Assert.That(accueil.TexteDeLaFiche, Does.StartWith(Fiche("Habitants du pays : 1", "Avec ses vassaux : en lecture…")));
            Afficher(); Assert.That(accueil.TexteDeLaFiche, Does.StartWith(Fiche("Habitants du pays : 1", "Règne aussi sur : Hollande")), "sans vassal, la maison n'en annonce pas");
            accueil.Designer(301); Afficher(); Assert.That(accueil.TexteDeLaFiche, Does.StartWith("Habitants du pays : 0\n"));
            // Des vassaux qui sont tous du pays : son nombre les compte déjà, il ne se redit pas.
            Rebatir(() => terres, id => Maison(id, 1, "plausible-1"), Wittelsbach); await Lu(); accueil.Designer(300); Afficher(); Assert.That(accueil.TexteDeLaFiche, Does.Not.Contain("vassaux"));
            Rebatir(() => terres, id => Lecture<TerresDuPays>.Absent("pays : service coupé"), Wittelsbach); await Lu(); accueil.Designer(300); Afficher();
            Assert.That(accueil.TexteDeLaFiche, Does.Contain("\nAvec ses vassaux : " + MotsDuPays.ABSENTE + "\n"));
        }

        [Test] public async Task Un_nom_de_maison_en_de_ne_double_pas_la_particule()
        {
            var terres = TerresDeWittelsbach(new Dictionary<string, long> { ["puissance-60"] = 250000 });
            foreach (var (nomDeLaMaison, attendu) in new[] { ("de Basse Haie", "Maison de Basse Haie"), ("d'Avesnes", "Maison d'Avesnes"), ("Basse Haie", "Maison de Basse Haie"), ("Évreux", "Maison d'Évreux") })
            {
                var fiche = Fiche("grande-44", nomDeLaMaison, "grande maison", "puissance-60", "Hainaut", "Straubing", 10600, new VilleJouable(true, "scene", null));
                Rebatir(() => terres, id => Maison(id, 900000, "plausible-1"), fiche); await Lu(); accueil.Designer(300); Afficher(); Assert.That(JugesDeLEcran.Montre(toile.transform, attendu), Is.True, nomDeLaMaison);
            }
        }

        // « Commencer » ne fait que choisir : l'accueil n'a pas la main sur l'horloge, et sa phrase ne promet pas de lancer le temps.
        [Test] public async Task Commencer_depose_le_choix_par_maison_une_seule_fois_et_laisse_le_temps_en_pause()
        {
            await Lu(); Bouton("Émirat du Zab").onClick.Invoke(); Afficher();
            Assert.That(accueil.Montree.Id, Is.EqualTo("seigneurie-6"));
            await accueil.Lancer(); Afficher();
            Assert.That(choix, Is.EqualTo(new[] { "seigneurie-6" }), "le choix part par l'identifiant de la maison");
            Assert.That(LecturePartie.IntentionDeChoix(choix[0]), Is.EqualTo("{\"type\":\"choisir_depart\",\"maison\":\"seigneurie-6\"}"));
            Assert.That(accueil.Ouvert, Is.False, "un choix reçu ferme l'accueil, sans attendre la maison servie"); Assert.That(accueil.Panneau.gameObject.activeSelf, Is.False);
            await accueil.Lancer(); await accueil.Lancer(); Assert.That(choix.Count, Is.EqualTo(1), "le choix part deux fois");
            // La maison servie ensuite laisse l'accueil fermé, et il ne revient pas.
            maisonServie = "seigneurie-6"; await Lu(); Assert.That(accueil.Ouvert, Is.False); Assert.That(accueil.Panneau.gameObject.activeSelf, Is.False);
            maisonServie = null; await Lu(); Assert.That(accueil.Ouvert, Is.False);
        }

        // Le monde a accepté le choix : l'accueil se ferme sans attendre le jour qui l'applique, garde le nom du pays envoyé, et ne revient pas.
        [Test] public async Task Un_choix_recu_ferme_l_accueil_qui_ne_revient_pas_et_garde_le_pays_choisi()
        {
            await Lu(); Assert.That(accueil.Choisi, Is.Null, "rien n'est parti");
            Bouton("Émirat du Zab").onClick.Invoke(); Afficher();
            Assert.That(accueil.Ouvert, Is.True); Assert.That(accueil.Choisi, Is.Null, "choisir dans la liste n'envoie rien");
            await accueil.Lancer(); Afficher();
            Assert.That(partie.Recu?.Acceptee, Is.True, "le choix n'est pas reçu : échantillon vide"); Assert.That(maisonServie, Is.Null, "la maison n'est pas servie");
            Assert.That(accueil.Ouvert, Is.False); Assert.That(accueil.Panneau.gameObject.activeSelf, Is.False); Assert.That(accueil.Choisi, Is.EqualTo("Émirat du Zab"));
            Afficher(); Assert.That(accueil.Ouvert, Is.False, "un second affichage rouvre l'accueil");
            await Lu(); Assert.That(accueil.Ouvert, Is.False, "une lecture sans maison rouvre l'accueil"); Assert.That(accueil.Panneau.gameObject.activeSelf, Is.False);
            Assert.That(accueil.Choisi, Is.EqualTo("Émirat du Zab"));
        }

        [Test] public async Task Un_choix_refuse_laisse_l_accueil_ouvert()
        {
            reponse = RecuIntention.Refusee(409, "départ déjà choisi : seigneurie-1");
            await Lu(); accueil.Prendre(Bar); Afficher(); await accueil.Lancer(); Afficher();
            Assert.That(partie.Recu?.Acceptee, Is.False, "le refus n'est pas reçu : échantillon vide"); Assert.That(partie.Recu, Is.Not.Null);
            Assert.That(accueil.Ouvert, Is.True); Assert.That(accueil.Panneau.gameObject.activeSelf, Is.True);
            await Lu(); Assert.That(accueil.Ouvert, Is.True, "un refus ferme l'accueil");
        }

        // Le suzerain se dit par son pays, comme au survol de la carte ; sa maison ne parle que si le pays manque.
        [Test] public async Task Le_suzerain_de_la_fiche_se_dit_par_son_pays_et_par_sa_maison_sans_pays()
        {
            FicheJouable AvecSuzerain(string nomDuPays) => new FicheJouable(Valois.Id, Valois.Nom, Valois.Sorte, Valois.Lieux, Valois.Pays, Valois.Regne, Valois.Siege,
                new SuzerainJouable("grande-5", "Hafsides", new IdentiteDePays("puissance-5", nomDuPays)), Valois.Ville);
            string Ligne() => accueil.TexteDeLaFiche.Split('\n').Single(l => l.StartsWith("Suzerain"));
            var fiche = AvecSuzerain("Ifriqiya"); Rebatir(() => Terres, Habitants, fiche); await Lu(); accueil.Prendre(fiche); Afficher();
            Assert.That(Ligne(), Is.EqualTo("Suzerain : Ifriqiya"));
            fiche = AvecSuzerain(null); Rebatir(() => Terres, Habitants, fiche); await Lu(); accueil.Prendre(fiche); Afficher();
            Assert.That(Ligne(), Is.EqualTo("Suzerain : Hafsides"), "sans nom de pays, la maison du suzerain");
            Rebatir(() => Terres, Habitants, Valois); await Lu(); accueil.Designer(200); Afficher(); Assert.That(Ligne(), Is.EqualTo("Suzerain : aucun"));
        }

        // Le monde n'applique un choix qu'au jour suivant : un choix accepté joue ce jour-là, un seul, pour que le pays s'ouvre ; un refus n'en joue aucun, et se dit.
        [Test] public async Task Un_choix_accepte_joue_un_seul_jour_et_un_refus_se_dit()
        {
            int jours = 0; Lecture<JourJoue> Jouer() { jours++; return Lecture<JourJoue>.Absent("jour non joué"); }
            void Neuf() { Object.DestroyImmediate(accueil.Panneau.gameObject); accueil = new AccueilDuPays(toile.transform, () => partie, () => Terres, Habitants, Jouer); }
            Neuf(); await Lu(); accueil.Designer(200); Afficher(); UnityEngine.TestTools.LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("jour non joué")); await accueil.Lancer(); Assert.That((string.Join(",", choix), jours), Is.EqualTo(("grande-3", 1)));
            Fermer(); Ouvrir(); reponse = RecuIntention.Refusee(409, "départ déjà choisi : seigneurie-1"); Neuf(); await Lu(); accueil.Prendre(Bar); Afficher(); await accueil.Lancer(); Afficher();
            Assert.That(jours, Is.EqualTo(1), "un refus joue un jour"); Assert.That(accueil.TexteDeLEtat, Does.StartWith("Demande refusée : ")); Assert.That(JugesDeLEcran.Montre(toile.transform, accueil.TexteDeLEtat), Is.True, "le refus ne se lit pas à l'écran"); JugesDeLEcran.Juger(toile.transform, "seigneurie-1");
        }

        // La fenêtre grandit, le monde en pause : rien d'autre ne réveille l'accueil, et la largeur d'un texte change avec l'échelle de l'écran.
        [Test] public async Task A_une_autre_echelle_l_accueil_se_mesure_a_neuf()
        {
            var ecran = toile.GetComponent<Canvas>(); ecran.scaleFactor = 1 / 3f; await Lu(); accueil.Designer(200); Afficher(); Assert.That(DefautsDeLEcran.Debordent(toile.transform), Is.Empty);
            ecran.scaleFactor = 1; Assert.That(DefautsDeLEcran.Debordent(toile.transform), Is.Not.Empty, "échantillon vide : ces textes gardent leur largeur d'une échelle à l'autre");
            accueil.Afficher(); Assert.That(DefautsDeLEcran.Debordent(toile.transform), Is.Empty);
        }

        [Test] public async Task Un_pays_que_le_monde_ne_propose_pas_garde_Commencer_grise_avec_sa_raison()
        {
            await Lu(); lectures.Clear(); accueil.Designer(700); Afficher();
            Assert.That(accueil.Montree, Is.Null); Assert.That(accueil.TexteDuNom, Is.EqualTo("Venise")); Assert.That(accueil.TexteDeLaFiche, Is.EqualTo("Habitants du pays : " + N(150000)));
            Assert.That(accueil.Commencer.interactable, Is.False); Assert.That(accueil.PhraseDeCommencer, Does.Contain("\n" + AccueilDuPays.NON_JOUABLE));
            await accueil.Lancer(); Assert.That(choix, Is.Empty); Assert.That(lectures, Is.Empty, "aucun habitant lu pour un pays sans fiche");
        }

        [Test] public async Task Une_capitale_batie_est_conseillee_a_sa_place_servie_meme_sans_etre_une_seigneurie()
        {
            var savoie = Fiche("grande-12", "Savoie", "grande maison", "puissance-12", "Comté de Savoie", "Chambéry", 10433, new VilleJouable(true, "3d/unity/Assets/ForgeLocal3D/Montagne/Scenes/Forge_Montagne_Ville.unity", null));
            Rebatir(() => Terres, Habitants, savoie, Zab, Bar, Valois); await Lu();
            Assert.That(accueil.Conseilles().Select(f => f.Id), Is.EqualTo(new[] { "grande-12", Zab.Id, Bar.Id }), "la Savoie bâtie d'abord ; les Valois, sans ville, restent hors de la liste");
        }

        [Test] public async Task Les_departs_conseilles_sont_les_seigneuries_servies_nommees_par_leur_pays()
        {
            Assert.That(accueil.Conseilles(), Is.Empty, "rien de conseillé avant la lecture");
            await Lu();
            var liste = accueil.Panneau.GetComponentsInChildren<Button>().Select(b => b.name).Where(n => n != AccueilDuPays.SIEGE && n != AccueilDuPays.COMMENCER).ToArray();
            Assert.That(liste.Take(2), Is.EqualTo(new[] { "Duché de Bar", "Émirat du Zab" })); Assert.That(liste, Has.None.EqualTo("France"), "un pays sans ville bâtie ni seigneurie est conseillé");
            Assert.That(accueil.Conseilles().Select(f => f.Siege.CellId), Is.EqualTo(new long?[] { 10340, 10103 }));
            JugesDeLEcran.Juger(toile.transform, "seigneurie-1", "seigneurie-6");
            // Avant que les terres soient lues, le siège d'un départ conseillé se reconnaît encore.
            accueil = new AccueilDuPays(toile.transform, () => partie, () => null, Habitants); Afficher();
            accueil.Designer(10103); Afficher(); Assert.That(accueil.Montree.Id, Is.EqualTo("seigneurie-6"));
            accueil.Designer(200); Afficher(); Assert.That(accueil.Montree.Id, Is.EqualTo("seigneurie-6"), "sans terres lues, une autre terre ne montre rien");
        }

        // La plus longue fiche tient dans le panneau, et « Commencer » reste sous elle, plus haut que toute autre commande.
        [Test] public async Task La_plus_longue_fiche_tient_dans_le_panneau_au_dessus_de_Commencer()
        {
            var longue = new FicheJouable("grande-9", "Wittelsbach-Straubing-Hollande", "seigneurie", 4, new IdentiteDePays("puissance-10", "Archevêché de Trèves et comté de Vianden"), new[] { new IdentiteDePays("puissance-9", "Saint-Empire"), new IdentiteDePays("puissance-11", "Royaume de Hongrie et de Croatie"), new IdentiteDePays("puissance-12", "Moravie") },
                new SiegeJouable("Saint-Jean-de-Maurienne", "Saint-Jean-de-Maurienne", 10500), new SuzerainJouable("grande-5", "Hafsides", new IdentiteDePays("puissance-5", "Terre des Brankovic et des Lazarevic")), new VilleJouable(false, null, RAISON_PARIS));
            Rebatir(() => Terres, Habitants, longue, Zab, Bar); await Lu(); accueil.Prendre(longue); Afficher(); JugesDeLEcran.Juger(toile.transform, "grande-9");
            Assert.That(accueil.Panneau.sizeDelta.x, Is.EqualTo(AccueilDuPays.LARGEUR)); var commencer = (RectTransform)accueil.Commencer.transform; var page = (RectTransform)accueil.Panneau.Find("Page");
            Assert.That(DefautsDeLEcran.Recouvrements(page, commencer), Is.Empty); Rect cadre = DefautsDeLEcran.Place(accueil.Panneau), bas = DefautsDeLEcran.Place(commencer); Assert.That(cadre.yMin <= bas.yMin && cadre.xMax >= bas.xMax, Is.True, "« Commencer » sort du panneau");
            Assert.That(commencer.sizeDelta.y, Is.GreaterThan(Pieces.BOUTON), "« Commencer » est un gros bouton");
        }
    }
}
