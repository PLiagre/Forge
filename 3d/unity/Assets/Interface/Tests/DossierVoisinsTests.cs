using System;
using Forge.Pont;
using NUnit.Framework;

namespace Forge.Interface.Tests
{
    public sealed class DossierVoisinsTests
    {
        const string Maisons = "{\"tick\":60,\"nombre\":1,\"maisons\":[{\"id\":\"grande-10\",\"nom\":\"Maison témoin\"}]}";
        const string Geste = "{\"tick\":25,\"intention\":{\"type\":\"tracer_route\",\"maison\":\"grande-10\",\"cell\":10466},\"raison\":{\"regle\":\"route_si_bourg_affame\",\"bourg\":{\"population\":21,\"duree_faim_ticks\":1,\"dette_alimentaire_kg\":14.5,\"nourriture_kg\":0.4}}}";
        static DocumentDuMonde Document(string gestes, int compte = 1) => new DocumentDuMonde("{\"tick\":60,\"date\":{\"annee\":1400,\"jour_de_l_annee\":61},\"maisons_actives_30j\":" + compte + ",\"releve\":[" + gestes + "]}");
        static readonly Func<long, string> Bourg = c => c == 10466 ? "Milan" : throw new ArgumentException("terre inattendue : " + c);
        [Test] public void Le_journal_lit_la_maison_la_raison_et_le_recu_sans_inventer_un_effet()
        {
            string texte = DossierVoisins.Decrire(Document(Geste), new DocumentDuMonde(Maisons), Bourg);
            foreach (string attendu in new[] { "Maison témoin", "Maison témoin · il y a 35 jours", "Tracer une route à Milan", "14,5 kg", "0,4 kg", "Ordre reçu", "Activité des premiers 30 jours : 1 maison" }) StringAssert.Contains(attendu, texte);
            string refuse = Geste.Insert(Geste.Length - 1, ",\"refus\":\"terrain interdit\"");
            StringAssert.Contains("Refus : terrain interdit", DossierVoisins.Decrire(Document(refuse), new DocumentDuMonde(Maisons), Bourg));
        }
        [Test] public void Les_doublons_et_les_gestes_du_futur_sont_refuses()
        {
            var noms = new DocumentDuMonde(Maisons);
            Assert.Throws<ArgumentException>(() => DossierVoisins.Decrire(Document(Geste + "," + Geste), noms, Bourg));
            Assert.Throws<ArgumentException>(() => DossierVoisins.Decrire(Document(Geste.Replace("25", "61")), noms, Bourg));
            Assert.Throws<ArgumentException>(() => DossierVoisins.Decrire(Document(Geste.Replace("\"raison\"", "\"autre\"")), noms, Bourg));
        }
        // Ce que les syndics du joueur font chez lui se lit dans le livre de sa ville : ce n'est pas l'ordre d'une autre maison.
        [Test] public void Les_gestes_des_syndics_du_joueur_ne_sont_pas_ceux_des_autres()
        {
            const string Syndics = "{\"tick\":60,\"syndics\":10433,\"intention\":{\"type\":\"batir_sur_un_lot\",\"maison\":\"grande-10\",\"cell\":10433,\"lot\":636,\"usage\":\"moulin\"},\"raison\":{\"regle\":\"atelier_du_bien_qui_manque\"}}"; var noms = new DocumentDuMonde(Maisons);
            Assert.AreEqual(DossierVoisins.Decrire(Document(Geste), noms, Bourg), DossierVoisins.Decrire(Document(Geste + "," + Syndics), noms, Bourg)); StringAssert.Contains("Aucun ordre transmis", DossierVoisins.Decrire(Document(Syndics), noms, Bourg));
        }
        // Le même jour, une maison peut donner le même ordre à deux de ses villes.
        [Test] public void Un_ordre_a_deux_villes_n_est_pas_un_doublon()
        {
            string Consigne(int terre) => "{\"tick\":60,\"intention\":{\"type\":\"donner_une_consigne\",\"maison\":\"grande-10\",\"cell\":" + terre + ",\"consigne\":\"d_abord\",\"valeur\":\"four\"},\"raison\":{\"regle\":\"metier_du_bien_qui_manque\"}}"; var noms = new DocumentDuMonde(Maisons);
            Assert.DoesNotThrow(() => DossierVoisins.Decrire(Document(Consigne(10433) + "," + Consigne(10466)), noms, Bourg)); Assert.Throws<ArgumentException>(() => DossierVoisins.Decrire(Document(Consigne(10433) + "," + Consigne(10433)), noms, Bourg));
        }
        [Test] public void Un_releve_vide_et_une_mesure_inachevee_restent_explicites()
        {
            string texte = DossierVoisins.Decrire(Document("", -1), new DocumentDuMonde(Maisons), Bourg);
            StringAssert.Contains("Aucun ordre transmis", texte);
            StringAssert.Contains("mesure en cours", texte);
        }
        [Test] public void Les_ordres_de_grenier_et_de_part_se_lisent_sans_terre()
        {
            const string Grenier = "{\"tick\":60,\"intention\":{\"type\":\"ouvrir_grenier\",\"maison\":\"grande-10\",\"kg\":1200},\"raison\":{\"regle\":\"secours_apres_faim\"}}";
            const string Part = "{\"tick\":59,\"intention\":{\"type\":\"fixer_part\",\"maison\":\"grande-10\",\"part\":0.08},\"raison\":{\"regle\":\"part_sur_projets_et_gens\"}}";
            var noms = new DocumentDuMonde(Maisons);
            string texte = null;
            Assert.DoesNotThrow(() => texte = DossierVoisins.Decrire(Document(Geste + "," + Grenier + "," + Part), noms, Bourg));
            Assert.AreEqual("Journal du jour 61 de 1400", texte.Split('\n')[0]);
            foreach (string attendu in new[] { "Maison témoin · ce jour", "Maison témoin · il y a 1 jour", "Maison témoin · il y a 35 jours",
                "Tracer une route à Milan", "Bourg affamé : 21 habitants, 1 jour de faim." }) StringAssert.Contains(attendu, texte);
            Assert.AreEqual(3, texte.Split(new[] { "Ordre non interprété par cette vue" }, StringSplitOptions.None).Length);
            Assert.IsNull(TexteDuMonde.Interdit(texte, "10466"));
            Assert.IsNull(TexteDuMonde.SansUnite(texte));
            var sansDate = new DocumentDuMonde("{\"tick\":60,\"maisons_actives_30j\":1,\"releve\":[" + Geste + "]}");
            StringAssert.Contains("Date", Assert.Throws<ArgumentException>(() => DossierVoisins.Decrire(sansDate, noms, Bourg)).Message);
            Assert.AreEqual("Journal indisponible : déclaré absent par le monde", DossierVoisins.Indisponible("Champ absent : cell 10466"));
        }
        const string Champ = "{\"tick\":57,\"intention\":{\"type\":\"tracer_route\",\"maison\":\"grande-10\",\"cell\":10466},\"raison\":{\"regle\":\"route_vers_le_champ\",\"faim_du_bourg_ticks\":3,\"champs_nourriture_kg\":[0,455,1552,512],\"champ_vise\":3,\"journees\":80,\"cout_kg\":240,\"grenier_nourriture_kg\":702932.7,\"reserve_voulue_kg\":426720,\"ecart_degres\":0}}";
        static readonly Func<long, long, string> Lieu = (c, r) => c == 10466 && r == 0 ? "Milan" : c == 10466 && r == 3 ? "Lambrate" : throw new ArgumentException("lieu inattendu : " + c + "/" + r);
        [Test] public void La_route_vers_le_champ_dit_la_faim_le_champ_et_son_cout()
        {
            var noms = new DocumentDuMonde(Maisons);
            string texte = DossierVoisins.Decrire(Document(Champ + "," + Geste), noms, Lieu);
            foreach (string attendu in new[] { "Maison témoin · il y a 3 jours", "Faim du bourg : 3 jours sur le dernier mois.",
                "Champ visé : Lambrate, 1,55 t de vivres, le plus plein des 4 lieux autour du bourg.",
                "Coût : 80 jours de travail, 240 kg · Grenier : 703 t · Réserve voulue : 427 t.",
                "Bourg affamé : 21 habitants, 1 jour de faim." }) StringAssert.Contains(attendu, texte);
            StringAssert.DoesNotContain("Raison non interprétée", texte);
            Assert.IsNull(TexteDuMonde.Interdit(texte, "10466"));
            Assert.IsNull(TexteDuMonde.SansUnite(texte));
            foreach (string faux in new[] { Champ.Replace("\"champ_vise\":3", "\"champ_vise\":0"), Champ.Replace("\"champ_vise\":3", "\"champ_vise\":5"), Champ.Replace("\"cout_kg\":240,", "") })
                Assert.Throws<ArgumentException>(() => DossierVoisins.Decrire(Document(faux), noms, Lieu));
            StringAssert.Contains("Nom du lieu non fourni", Assert.Throws<ArgumentException>(() => DossierVoisins.Decrire(Document(Champ), noms, Bourg)).Message);
        }
    }
}
