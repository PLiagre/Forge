using System;
using System.Linq;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace Forge.Interface.Tests
{
    public sealed class DossierTerritoireTests
    {
        const string Date = "\"date\":{\"annee\":1400,\"jour_de_l_annee\":9},";
        const string Debut = "{\"tick\":8,\"cell_id\":7," + Date + "\"population\":17,\"lieux\":[";
        const string Premier = "{\"rang\":0,\"nom\":\"Bourg témoin\",\"population\":7,\"surface_km2\":12,\"maitre\":null,\"stocks\":{\"nourriture\":0},\"flux_30j\":null}";
        const string Second = "{\"rang\":2,\"nom\":\"Hameau témoin\",\"population\":10,\"surface_km2\":15,\"maitre\":null,\"stocks\":{\"nourriture\":9},\"flux_30j\":null}";

        // Les terres témoins, comme `/terres` les sert sur le monde livré : chaque pays avec sa maison, sauf la terre sans État des Tribus du
        // désert (`sans-etat-desert`), que le monde sert sans maison. Tournai au Hainaut (prince d'Empire, sans suzerain), Avignon aux États de
        // l'Église, Bordeaux à la Guyenne, vassale de l'Angleterre, la terre de Pampelune à la Navarre avec un lieu castillan (rang 2), la terre
        // de Bar-le-Duc au Duché de Bar, vassal de la France, avec un lieu français (rang 2), une terre des Tribus du désert, et une terre sans pays.
        public const long TOURNAI = 20, AVIGNON = 21, BORDEAUX = 22, PAMPELUNE = 23, SANS_PAYS = 24, BAR = 25, DESERT = 26;
        public static TerresDeLaCarte Terres() => new TerresDeLaCarte(8, new DateDuMonde(1400, 9),
            new[] { new PaysDeLaCarte("puissance-60", "Hainaut", new IdentiteDeMaison("grande-60", "Wittelsbach-Straubing"), ensemble: "Saint-Empire"),
                new PaysDeLaCarte("puissance-12", "États de l'Église", new IdentiteDeMaison("institution-12", "États de l'Église")),
                new PaysDeLaCarte("puissance-42", "Guyenne", new IdentiteDeMaison("grande-1", "Lancastre"), suzerain: "puissance-1"), new PaysDeLaCarte("puissance-1", "Angleterre", new IdentiteDeMaison("grande-1", "Lancastre")),
                new PaysDeLaCarte("puissance-7", "Navarre", new IdentiteDeMaison("grande-7", "Évreux")), new PaysDeLaCarte("puissance-5", "Castille", new IdentiteDeMaison("grande-5", "Trastamare")),
                new PaysDeLaCarte("seigneurie-1", "Duché de Bar", new IdentiteDeMaison("seigneurie-1", "Bar"), suzerain: "puissance-3"), new PaysDeLaCarte("puissance-3", "France", new IdentiteDeMaison("grande-3", "Valois")),
                new PaysDeLaCarte("sans-etat-desert", "Tribus du désert") },
            new[] { new TerreLue(TOURNAI, "plausible-20-0", "puissance-60"), new TerreLue(AVIGNON, "institution-12", "puissance-12"), new TerreLue(BORDEAUX, "grande-31", "puissance-42"),
                new TerreLue(PAMPELUNE, "grande-7", "puissance-7", autresPays: new[] { new LieuDAutrePays(2, "plausible-23-2", "puissance-5") }), new TerreLue(SANS_PAYS, null, null),
                new TerreLue(BAR, "seigneurie-1", "seigneurie-1", autresPays: new[] { new LieuDAutrePays(2, "plausible-25-2", "puissance-3") }), new TerreLue(DESERT, "plausible-26-0", "sans-etat-desert") },
            new System.Collections.Generic.Dictionary<string, long> { ["puissance-60"] = 250000, ["puissance-12"] = 61000, ["puissance-42"] = 412300, ["puissance-1"] = 2100000, ["puissance-7"] = 98000,
                ["puissance-5"] = 3400000, ["seigneurie-1"] = 24947, ["puissance-3"] = 9100000, ["sans-etat-desert"] = 51234 });
        // Le dossier `/lieu` d'une terre, avec le bloc `noms` du monde livré : son bourg, tenu par `maitreDuBourg` (une grande maison, sinon
        // la seigneurie de Bar), et un hameau de rang 2 tenu par un seigneur plausible, servi par sa désignation.
        public const string PLAUSIBLE = "Seigneur de la campagne de Tournai, au nord";
        public static DocumentDuMonde Lieu(long cell, string bourg, int tick = 8, long population = 12345, string maitreDuBourg = "grande-60") => new DocumentDuMonde(LieuServi(cell, bourg, tick, population, maitreDuBourg));
        static string LieuServi(long cell, string bourg, int tick = 8, long population = 12345, string maitreDuBourg = "grande-60") => "{\"tick\":" + tick + ",\"cell_id\":" + cell + "," + Date + "\"population\":" + population + ","
            + "\"noms\":{\"maisons\":{\"grande-60\":{\"nom\":\"Wittelsbach-Straubing\",\"prenom_chef\":null,\"sorte\":\"grande maison\"},\"seigneurie-1\":{\"nom\":\"Bar\",\"prenom_chef\":null,\"sorte\":\"seigneurie\"},"
            + "\"plausible-1\":{\"nom\":\"" + PLAUSIBLE + "\",\"prenom_chef\":\"Jean\",\"sorte\":\"plausible\"}}},\"lieux\":["
            + "{\"rang\":0,\"nom\":\"" + bourg + "\",\"population\":12000,\"surface_km2\":12,\"maitre\":\"" + maitreDuBourg + "\",\"stocks\":{\"nourriture\":1234.5},\"flux_30j\":{\"preleve_kg\":2500,\"partis_personnes\":3,\"arrives_personnes\":1}},"
            + "{\"rang\":2,\"nom\":\"Hameau témoin\",\"population\":345,\"surface_km2\":15,\"maitre\":\"plausible-1\",\"stocks\":{\"nourriture\":9},\"flux_30j\":null}]}";
        static string N(long n) => TexteDuMonde.Nombre(n);
        static string Dire(DocumentDuMonde lieu, TerresDeLaCarte terres, long cell, long rang) => DossierTerritoire.Dire(null, lieu, terres, cell, rang).EnTexte;
        static string Lignes(params string[] lignes) => string.Join("\n", lignes);

        // L'infobulle d'une terre porte le pays du lieu, son nom, puis une ligne par chose à savoir ; elle parle en noms et en unités.
        [Test] public void L_infobulle_dit_le_pays_du_lieu_puis_le_lieu_et_son_seigneur()
        {
            string texte = Dire(Lieu(TOURNAI, "Tournai"), Terres(), TOURNAI, 0);
            Assert.That(texte, Is.EqualTo(Lignes("Hainaut", "Tournai", "Ensemble : Saint-Empire", "Habitants du lieu : " + N(12000), "Habitants de la province : " + N(12345), "Habitants du pays : " + N(250000), "Seigneur : Maison de Wittelsbach-Straubing")));
            foreach (var interdit in new[] { "rang", "tick", "1234", "Suzerain", "Partagée" }) StringAssert.DoesNotContain(interdit, texte);
            Assert.IsNull(TexteDuMonde.Interdit(texte, "10340", "puissance-60", "grande-60", "plausible-1"), texte);
            // Un lieu qui n'est pas le bourg dit aussi sa province.
            StringAssert.Contains("Hameau témoin\nEnsemble : Saint-Empire\nProvince : Tournai\nHabitants du lieu : " + N(345), Dire(Lieu(TOURNAI, "Tournai"), Terres(), TOURNAI, 2));
        }

        // Une province dont un lieu est d'un autre pays le nomme, du côté de chacun : ses habitants, tous pays confondus, ne contredisent pas ceux du pays.
        [Test] public void Une_province_dont_un_lieu_est_d_un_autre_pays_le_nomme()
        {
            var terres = Terres(); var bar = Lieu(BAR, "Bar-le-Duc", population: 49868, maitreDuBourg: "seigneurie-1");
            Assert.That(Dire(bar, terres, BAR, 0), Is.EqualTo(Lignes("Duché de Bar", "Bar-le-Duc", "Vassal de : France", "Partagée avec : France", "Habitants du lieu : " + N(12000), "Habitants de la province : " + N(49868), "Habitants du pays : " + N(24947), "Seigneur : Maison de Bar")));
            Assert.That(Dire(bar, terres, BAR, 2), Is.EqualTo(Lignes("France", "Hameau témoin", "Province : Bar-le-Duc", "Partagée avec : Duché de Bar", "Habitants du lieu : " + N(345), "Habitants de la province : " + N(49868), "Habitants du pays : " + N(9100000), "Seigneur : Seigneur local")));
            Assert.That(DossierTerritoire.PaysDeLaProvince(terres, BAR), Is.EqualTo(new[] { "Duché de Bar", "France" })); Assert.That(DossierTerritoire.PaysDeLaProvince(terres, TOURNAI), Is.EqualTo(new[] { "Hainaut" }));
            Assert.That(DossierTerritoire.PaysDeLaProvince(null, BAR), Is.Empty); StringAssert.DoesNotContain("Partagée", Dire(bar, null, BAR, 0));
            // Trop de pays pour une ligne : ils se comptent.
            var partagee = new TerresDeLaCarte(8, new DateDuMonde(1400, 9), new[] { "Archevêché de Trèves", "Palatinat", "Duché de Luxembourg" }.Select((nom, i) => new PaysDeLaCarte("p" + i, nom, new IdentiteDeMaison("m" + i, nom))),
                new[] { new TerreLue(BAR, "m0", "p0", autresPays: new[] { new LieuDAutrePays(1, "m1", "p1"), new LieuDAutrePays(2, "m2", "p2") }) });
            StringAssert.Contains("Partagée avec : 2 pays", Dire(bar, partagee, BAR, 0));
        }

        // Un seigneur plausible n'est pas une maison de l'histoire : il ne s'écrit jamais « Maison … », ni par le nom que le monde lui sert.
        // Une grande maison et une seigneurie se disent « maison » ; une sorte que le dossier ne sert pas se dit.
        [Test] public void Une_maison_de_sorte_plausible_ne_s_ecrit_jamais_maison()
        {
            string tenu = Dire(Lieu(TOURNAI, "Tournai", maitreDuBourg: "plausible-1"), Terres(), TOURNAI, 0);
            StringAssert.EndsWith("\nSeigneur : Seigneur local", tenu); StringAssert.DoesNotContain("aison", tenu); StringAssert.DoesNotContain(PLAUSIBLE, tenu);
            StringAssert.EndsWith("\nSeigneur : non transmis", Dire(new DocumentDuMonde(LieuServi(TOURNAI, "Tournai").Replace(",\"sorte\":\"grande maison\"", "")), Terres(), TOURNAI, 0));
            StringAssert.EndsWith("\nSeigneur : Maison de Bar", Dire(Lieu(BAR, "Bar-le-Duc", maitreDuBourg: "seigneurie-1"), Terres(), BAR, 0));
        }

        // « de » s'élide devant une voyelle, et ne se double pas devant un nom qui porte déjà sa particule.
        [Test] public void De_s_elide_devant_une_voyelle_et_ne_se_double_pas()
        {
            Assert.That(new[] { "Avignon", "Évreux", "Tournai", "Lancastre-Aquitaine", "de Basse Haie", "d'Armagnac", "Œttingen" }.Select(DossierTerritoire.De),
                Is.EqualTo(new[] { "d'Avignon", "d'Évreux", "de Tournai", "de Lancastre-Aquitaine", "de Basse Haie", "d'Armagnac", "d'Œttingen" }));
            // Un nom qui commence par son article, comme une région sans ville (« Le Souf », « L'île de Jura ») : « le » et « les » se contractent avec « de ».
            Assert.That(new[] { "Le Souf", "La Rochelle", "Les Andelys", "L'île de Jura", "Le Mans" }.Select(DossierTerritoire.De),
                Is.EqualTo(new[] { "du Souf", "de La Rochelle", "des Andelys", "de L'île de Jura", "du Mans" }));
        }

        // Chaque nombre d'habitants dit ce qu'il compte : le lieu, la province ou le pays ; aucun ne s'écrit nu.
        [Test] public void Chaque_nombre_d_habitants_dit_ce_qu_il_compte()
        {
            var terres = Terres(); int vues = 0; var libelles = new[] { DossierTerritoire.DU_LIEU, DossierTerritoire.DE_LA_PROVINCE, DossierTerritoire.DU_PAYS };
            foreach (var (cell, bourg, rang) in new[] { (TOURNAI, "Tournai", 0L), (AVIGNON, "Avignon", 0L), (BORDEAUX, "Bordeaux", 2L), (PAMPELUNE, "Pampelune", 2L), (BAR, "Bar-le-Duc", 0L) })
                foreach (var ligne in DossierTerritoire.Dire(null, Lieu(cell, bourg), terres, cell, rang).Lignes.Where(l => l.valeur != null && l.valeur.Any(char.IsDigit))) { vues++; Assert.That(libelles, Does.Contain(ligne.libelle), ligne.valeur + " ne dit pas ce qu'il compte"); }
            Assert.That(vues, Is.EqualTo(15), "échantillon incomplet");
        }

        // Le pays se dit par son suzerain, sinon par son ensemble ; ni l'un ni l'autre : son nom seul. Un pays dont le monde ne sert pas les habitants le dit, sans nombre.
        [Test] public void Le_lieu_d_un_vassal_dit_son_pays_puis_son_suzerain()
        {
            var terres = Terres(); string Du(long cell, long rang = 0) => Dire(Lieu(cell, "Bourg"), terres, cell, rang);
            StringAssert.StartsWith("Guyenne\nBourg\nVassal de : Angleterre\n", Du(BORDEAUX)); StringAssert.StartsWith("États de l'Église\nBourg\nHabitants du lieu", Du(AVIGNON));
            StringAssert.Contains("\nHabitants du pays : " + N(412300), Du(BORDEAUX)); StringAssert.Contains("\nHabitants du pays : " + N(61000), Du(AVIGNON));
            var sansHabitants = new TerresDeLaCarte(8, new DateDuMonde(1400, 9), new[] { new PaysDeLaCarte("p", "Pays témoin", new IdentiteDeMaison("m", "Témoin")) }, new[] { new TerreLue(5, "m", "p") });
            StringAssert.Contains("\nHabitants du pays : " + MotsDuPays.ABSENTE + "\n", Dire(Lieu(5, "Bourg"), sansHabitants, 5, 0));
        }

        // Dans la terre partagée de Pampelune, le lieu castillan dit la Castille, et le bourg la Navarre.
        [Test] public void Le_lieu_castillan_de_la_terre_de_Pampelune_dit_la_Castille()
        {
            var terres = Terres(); var lieu = Lieu(PAMPELUNE, "Pampelune"); string castillan = Dire(lieu, terres, PAMPELUNE, 2);
            StringAssert.StartsWith("Castille\nHameau témoin\nProvince : Pampelune\nPartagée avec : Navarre\n", castillan); StringAssert.Contains("\nHabitants du pays : " + N(3400000), castillan);
            StringAssert.StartsWith("Navarre\nPampelune\nPartagée avec : Castille\n", Dire(lieu, terres, PAMPELUNE, 0)); StringAssert.StartsWith("Navarre\nDossier incomplet : ", Dire(lieu, terres, PAMPELUNE, 1));
        }

        // Le monde sert les Tribus du désert comme un pays sans maison : leur terre se dit sans État, sous son nom, sans habitants du pays ni seigneur présenté comme une
        // maison. Un lieu sans pays le dit aussi. Avant la lecture des terres, le pays attend.
        [Test] public void Une_terre_sans_etat_le_dit_et_l_attente_ne_montre_rien()
        {
            string desert = Dire(Lieu(DESERT, "Le Souf", maitreDuBourg: "plausible-1"), Terres(), DESERT, 0);
            Assert.That(desert, Is.EqualTo(Lignes("Tribus du désert", "Le Souf", "Terre sans État", "Habitants du lieu : " + N(12000), "Habitants de la province : " + N(12345), "Seigneur : Seigneur local")));
            StringAssert.StartsWith("Terre sans État\nBourg libre\nHabitants du lieu", Dire(Lieu(SANS_PAYS, "Bourg libre"), Terres(), SANS_PAYS, 0));
            Assert.That(Dire(null, null, 10340, 0), Is.EqualTo(Lignes(DossierTerritoire.PAYS_EN_LECTURE, DossierTerritoire.ATTENTE)));
        }

        // Un dossier d'une autre terre, sans lieu, sans bourg ou au rang répété ne se lit pas à moitié : il se dit incomplet.
        [Test] public void Un_dossier_faux_se_dit_incomplet_et_une_panne_se_dit()
        {
            string Lu(string lieux, long cell, long rang = 0) => Dire(new DocumentDuMonde(Debut + lieux + "]}"), null, cell, rang); StringAssert.DoesNotContain("incomplet", Lu(Premier, 7));
            foreach (var (lieux, cell, rang) in new[] { (Premier, 9L, 0L), (Premier + "," + Premier, 7L, 0L), ("", 7L, 0L), (Second, 7L, 2L), (Premier, 7L, 2L) }) StringAssert.StartsWith(DossierTerritoire.PAYS_EN_LECTURE + "\nDossier incomplet : ", Lu(lieux, cell, rang));
            const string raison = "Lecture refusée (404) : cell inconnu : reçu 10340"; LogAssert.Expect(LogType.Log, "TexteDuMonde : absence déclarée par le monde : " + raison);
            Assert.AreEqual(DossierTerritoire.PAYS_EN_LECTURE + "\nLecture indisponible : déclaré absent par le monde", DossierTerritoire.Dire(raison, null, null, 10340, 0).EnTexte);
        }
    }
}
