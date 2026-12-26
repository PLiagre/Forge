using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne.Tests
{
    // Les pages du livre, écrites d'après la réponse du service (`jeu/sim/tests/test_livre.py` prouve que c'est la sienne) : chaque nombre
    // est le sien et porte son unité, chaque code du monde a ses mots, et une ligne qui dit mener quelque part y mène.
    public sealed class LivreDeLaCiteTests
    {
        const string PONT = "Assets/ForgeLocal3D/Pont/Tests/";
        static LivreLu Livre { get { var l = ClientLivre.Relire(File.ReadAllText(PONT + "livre-chambery.json")); Assert.IsTrue(l.Presente, l.Absence); return l.Donnees; } }
        static CiteLue Cite { get { var l = ClientCite.Relire(File.ReadAllText(PONT + "cite-chambery.json")); Assert.IsTrue(l.Presente, l.Absence); return l.Donnees; } }
        static IEnumerable<string> Mots(LigneDite d) => new[] { d.Ligne.Libelle, d.Ligne.Note, d.Ligne.Faute, d.Ligne.Phrase }.Concat(d.Ligne.Mesures).Where(m => m != null);
        static void Propre(string dit) { Assert.IsNull(TexteDuMonde.Interdit(dit), dit); Assert.IsNull(TexteDuMonde.SansUnite(dit), dit); }
        static LigneDite Trouver(List<LigneDite> page, string cle) => page.Single(d => d.Ligne.Cle == cle);

        [Test]
        public void Chaque_ligne_se_dit_au_joueur_et_mene_ou_elle_dit()
        {
            var l = Livre; var c = Cite; int lignes = 0, menees = 0;
            foreach (var page in new[] { MotsDuLivre.DesMetiers(l), MotsDuLivre.DeLaHalle(l), MotsDuLivre.DuGrain(l), MotsDuLivre.DuPlan(l), MotsDuLivre.DesGestes(l, c) })
            {
                var cles = page.Where(d => d.Ligne.Cle != null).Select(d => d.Ligne.Cle).ToList(); CollectionAssert.AllItemsAreUnique(cles); Assert.IsNotEmpty(page);
                foreach (var d in page) { lignes++; foreach (string mot in Mots(d)) { Propre(mot); StringAssert.DoesNotContain("  ", mot); StringAssert.DoesNotContain("..", mot); } Assert.AreEqual(d.Lieux.Count > 0, d.Ligne.Phrase != null, d.Ligne.Libelle); if (d.Lieux.Count > 0) { menees++; Assert.IsNotNull(d.Ligne.Cle); } }
            }
            Assert.Greater(lignes, 35); Assert.Greater(menees, 25);
        }

        // Une mesure qui déborde de sa colonne perd son unité ou couvre sa voisine.
        [Test]
        public void Chaque_mesure_tient_dans_sa_colonne()
        {
            var l = Livre; var toile = new GameObject("Toile", typeof(Canvas)); int mesures = 0;
            try
            {
                foreach (var (dites, colonnes) in new[] { (MotsDuLivre.DesMetiers(l), MotsDuLivre.COLONNES_DES_METIERS), (MotsDuLivre.DeLaHalle(l), MotsDuLivre.COLONNES_DE_LA_HALLE), (MotsDuLivre.DuGrain(l), MotsDuLivre.COLONNES_DU_GRAIN), (MotsDuLivre.DuPlan(l), MotsDuLivre.COLONNES_DU_PLAN), (MotsDuLivre.DesGestes(l, Cite), MotsDuLivre.COLONNES_DES_GESTES) })
                {
                    var page = PageDeRegistre.Poser(toile.transform, "Page", 0, 0, LivreDeLaCite.LARGEUR - 48, 700, colonnes, _ => { }); page.Ecrire(dites.ConvertAll(d => d.Ligne));
                    foreach (var t in page.GetComponentsInChildren<Text>()) if (t.name == "Mesure" || t.name == "Libellé") { mesures++; Assert.LessOrEqual(t.preferredWidth, t.rectTransform.rect.width - (t.name == "Mesure" ? 10 : 0), "« " + t.text + " » ne tient pas"); }
                }
            }
            finally { Object.DestroyImmediate(toile); }
            Assert.Greater(mesures, 90);
        }

        [Test]
        public void Les_metiers_disent_leurs_bras_et_ce_qui_les_arrete()
        {
            var l = Livre; var page = MotsDuLivre.DesMetiers(l); Assert.AreEqual(l.Bras.Count, page.Count); var fours = l.Bras.Single(b => b.Metier == "boulangers"); var dite = Trouver(page, "metier:boulangers").Ligne;
            CollectionAssert.AreEqual(new[] { fours.Ateliers + " lieux", fours.Foyers + " foyers", fours.Bras + " bras" }, dite.Mesures); Assert.Greater(fours.Ateliers - fours.Ouverts, 1); Assert.AreEqual("Hier, " + (fours.Ateliers - fours.Ouverts) + " lieux sont restés fermés : faute de farine.", dite.Faute); Assert.AreEqual("Mène au premier de ses " + fours.Lieux.Count + " lieux ; cliquez encore pour le suivant.", dite.Phrase);
            var moulin = Trouver(page, "metier:meuniers").Ligne; Assert.AreEqual("La ville y prête 1 foyer de paysans.", moulin.Note); Assert.IsNull(moulin.Faute); Assert.AreEqual("1 lieu", moulin.Mesures[0]); Assert.AreEqual("Y mène : Moulin de la Leysse.", moulin.Phrase); StringAssert.Contains("trop peu de chalands", Trouver(page, "metier:marchands").Ligne.Faute);
            var champs = Trouver(page, "metier:paysans"); Assert.IsNull(champs.Ligne.Phrase); Assert.AreEqual(TexteDuMonde.Nombre(l.Bras.Single(b => b.Metier == "paysans").Personnes) + " personnes", champs.Ligne.Mesures[2]); Assert.AreEqual("3 chantiers", Trouver(page, "metier:ouvriers").Ligne.Mesures[0]);
            // Les malades sont comptés en personnes, sans foyer ni atelier.
            var malades = l.Bras.Single(b => b.Metier == "malades"); var alites = Trouver(page, "metier:malades").Ligne; Assert.Greater(malades.Personnes, 0); CollectionAssert.Contains(alites.Mesures, TexteDuMonde.Nombre(malades.Personnes) + " personnes"); CollectionAssert.DoesNotContain(alites.Mesures, "0 foyer");
            // Un seul lieu fermé s'accorde ; ce qui ferme un atelier a toujours ses mots.
            fours.Ouverts = fours.Ateliers - 1; Assert.AreEqual("Hier, 1 lieu est resté fermé : faute de farine.", Trouver(MotsDuLivre.DesMetiers(l), "metier:boulangers").Ligne.Faute); var arrets = new[] { "halle_pleine", "sans_matiere", "sans_bras", "hors_les_murs", "sans_chalands", "autre" }.Select(a => MotsDuLivre.Faute(a, "farine", "pain")).ToArray(); CollectionAssert.AllItemsAreUnique(arrets);
        }

        [Test]
        public void La_halle_dit_ce_qui_passe_ce_qui_manque_et_pourquoi()
        {
            var l = Livre; var page = MotsDuLivre.DeLaHalle(l); var pain = l.Biens.Single(b => b.Bien == "pain"); var dit = Trouver(page, "bien:pain"); CollectionAssert.AreEqual(new[] { "0 kg", TexteDuMonde.Masse(pain.EntreKg), TexteDuMonde.Masse(pain.SortKg), "47\u00A0%" }, dit.Ligne.Mesures);
            Assert.AreEqual("Il en manque : trop peu de moulins. Il y faudrait " + pain.Cause.FoyersDePlus + " foyers de plus.", dit.Ligne.Faute); Assert.AreSame(pain.Cause.Lieux, dit.Lieux, "un bien qui manque mène au maillon qui le retient"); StringAssert.StartsWith("Se mange dans la journée", dit.Ligne.Note);
            var planches = Trouver(page, "bien:planches"); Assert.AreEqual("Il en manquait hier ; de quoi y pourvoir attend à la halle.", planches.Ligne.Faute); Assert.AreEqual("99\u00A0%", planches.Ligne.Mesures[3]); var pourvues = l.Biens.Single(b => b.Bien == "planches"); var cause = pourvues.Cause; pourvues.Cause = null; Assert.IsNull(Trouver(MotsDuLivre.DeLaHalle(l), "bien:planches").Ligne.Faute, "un bien qui ne manque pas n'a pas de faute"); pourvues.Cause = cause; Assert.IsNull(Trouver(page, "bien:farine").Ligne.Mesures[3], "la farine ne se partage pas : elle attend le four");
            var entete = page.Single(d => d.Ligne.EnTete && d.Ligne.Mesures.Length == 4).Ligne; Assert.AreEqual("Depuis 30 jours", entete.Libelle); CollectionAssert.AreEqual(new[] { "En halle", "Entré", "Sorti", "Pourvus" }, entete.Mesures);
            var peaux = l.Matieres.Single(m => m.Matiere == "peaux"); StringAssert.EndsWith(" ; " + MotsDuLivre.Peser(peaux.DonneKgParJour) + " par jour au plus.", Trouver(page, "matiere:peaux").Ligne.Note); StringAssert.DoesNotContain("par jour", Trouver(page, "matiere:fer").Ligne.Note); Assert.IsNull(Trouver(page, "matiere:fer").Ligne.Faute);
            l.Matieres.Single(m => m.Matiere == "fer").Epuisee = l.Matieres.Single(m => m.Matiere == "fer").Manque = true; Assert.AreEqual("Il n'y en a plus, et des ateliers l'attendent.", Trouver(MotsDuLivre.DeLaHalle(l), "matiere:fer").Ligne.Faute);
            // Chaque raison du monde a ses mots, et presque plein n'est pas plein.
            var raisons = new[] { "sans_atelier", "trop_peu", "en_route", "sans_matiere", "sans_bras", "hors_les_murs", "autre" }.Select(a => MotsDuLivre.Manque(new CauseDuLivre { Usage = "forge", Arret = a, Matiere = a == "sans_matiere" ? "fer" : null, FoyersDePlus = 7 }, l)).ToArray(); CollectionAssert.AllItemsAreUnique(raisons); foreach (string r in raisons) Propre(r); StringAssert.Contains("pas assez de fer pour les forges", raisons[3]); Assert.AreEqual("99\u00A0%", MotsDuLivre.Centieme(0.9999)); Assert.AreEqual("100\u00A0%", MotsDuLivre.Centieme(1));
        }

        [Test]
        public void Le_grain_dit_ses_mouvements_et_la_faim()
        {
            var l = Livre; var page = MotsDuLivre.DuGrain(l); foreach (var (prefixe, postes) in new[] { ("panier:", l.Panier.Postes), ("grenier:", l.Grenier.Postes) }) foreach (var p in postes) { var d = Trouver(page, prefixe + p.Poste).Ligne; Assert.AreNotEqual("Autre", d.Libelle, p.Poste); Assert.AreEqual((p.Kg > 0 ? "+" : "") + MotsDuLivre.Peser(p.Kg), d.Mesures[0]); }
            var panier = Trouver(page, "panier").Ligne; Assert.AreEqual("De quoi manger " + (int)l.Panier.ReserveJours + " jours.", panier.Note); Assert.IsNull(panier.Faute); Assert.AreEqual(TexteDuMonde.Masse(l.Grenier.StockKg), Trouver(page, "grenier").Ligne.Mesures[0]); Assert.IsNull(Trouver(page, "grenier").Ligne.Note);
            // Tout ce qui fait entrer ou sortir du grain dans le moteur a ses mots.
            l.Panier.Postes = new[] { "recolte", "villages", "ventes", "moulins", "levee", "droits", "secours", "commerce", "repas", "departs", "guerre", "salaires" }.Select(p => new MouvementDuLivre { Poste = p, Kg = -3, Lieux = new List<LieuDuLivre>() }).ToList(); l.Grenier.Postes = new[] { "levees", "droits", "salaires", "pertes", "gestes", "guerre" }.Select(p => new MouvementDuLivre { Poste = p, Kg = 3, Lieux = new List<LieuDuLivre>() }).ToList();
            l.Panier.ReserveJours = 0.4; l.Panier.FaimJours = 3; l.Panier.DetteJours = 1.5; l.Grenier.StockKg = 5000; l.Grenier.ReserveKg = 49000; page = MotsDuLivre.DuGrain(l); foreach (var d in page) foreach (string mot in Mots(d)) Propre(mot); Assert.IsFalse(page.Any(d => d.Ligne.Libelle == "Autre")); CollectionAssert.AllItemsAreUnique(page.Where(d => d.Ligne.Cle != null && d.Ligne.Cle.StartsWith("panier:")).Select(d => d.Ligne.Libelle));
            panier = Trouver(page, "panier").Ligne; Assert.AreEqual("Pas de quoi manger un jour.", panier.Note); Assert.AreEqual("Tout le bourg a faim depuis 3 jours, et il manque à chacun 2 jours de grain.", panier.Faute); Assert.AreEqual("Les chantiers en laissent 49,0 t : sa réserve.", Trouver(page, "grenier").Ligne.Note); Assert.AreEqual("La réserve n'y est pas : les chantiers attendent.", Trouver(page, "grenier").Ligne.Faute);
        }

        [Test]
        public void Ce_que_la_ville_a_fait_seule_se_raconte()
        {
            var l = Livre; var c = Cite; var page = MotsDuLivre.DesGestes(l, c); Assert.AreEqual("Ce que les syndics ont fait", page[0].Ligne.Libelle); var dit = page[1].Ligne; Assert.AreEqual(("Bâtir : logis", "hier", "Elle avait brûlé."), (dit.Libelle, dit.Mesures.Single(), dit.Note)); int m = l.Gestes.FindIndex(x => x.Usage == "moulin"); dit = page[1 + m].Ligne;
            Assert.AreEqual(("Bâtir : moulin", "il y a " + l.Gestes[m].IlYAJours + " jours", "Pour le bien qui manquait le plus."), (dit.Libelle, dit.Mesures.Single(), dit.Note)); Assert.IsNull(dit.Faute); Assert.AreEqual("Mène à cette maison.", dit.Phrase);
            GesteDuLivre Geste(string quoi, string regle = null) => new GesteDuLivre { Geste = quoi, Regle = regle, Lot = -1, Kg = -1, Reserve = -1, Lieux = new List<LieuDuLivre>() };
            string Dire(GesteDuLivre x) { l.Gestes = new List<GesteDuLivre> { x }; var d = MotsDuLivre.DesGestes(l, c)[1]; foreach (string mot in Mots(d)) Propre(mot); return d.Ligne.Libelle; }
            var consigne = Geste("donner_une_consigne", "metier_du_bien_qui_manque"); consigne.DAbord = "forge"; Assert.AreEqual("Consigne : forge d'abord", Dire(consigne)); consigne.DAbord = ""; Assert.AreEqual("Consigne : aucun métier d'abord", Dire(consigne)); consigne.Reserve = 60; Assert.AreEqual("Consigne : garder 60 jours de grain", Dire(consigne)); consigne.Reserve = 0; Assert.AreEqual("Consigne : aucune réserve", Dire(consigne));
            var secours = Geste("ouvrir_grenier", "secours_apres_faim"); secours.Kg = 12000; Assert.AreEqual("Ouvrir le grenier : 12,0 t", Dire(secours)); var murs = Geste("agrandir_la_ville", "enceinte_quand_le_grenier_deborde"); murs.Ouvrage = ClientCite.ENCEINTE; Assert.AreEqual("Agrandir les murs", Dire(murs)); murs.Ouvrage = ClientCite.FORTERESSE; Assert.AreEqual("Agrandir le château", Dire(murs));
            var puits = Geste("batir_sur_un_lot", "puits_ou_l_eau_est_loin"); puits.Usage = ClientCite.PUITS; Assert.AreEqual("Creuser un puits", Dire(puits)); var refuse = Geste("amenager_une_maison"); refuse.Usage = "four"; refuse.Refus = "tick 33 : cellule 10433"; refuse.IlYAJours = 1; Assert.AreEqual("Aménager : four", Dire(refuse)); Assert.AreEqual("Refusé par le monde.", MotsDuLivre.DesGestes(l, c)[1].Ligne.Faute); Assert.AreEqual("hier", MotsDuLivre.DesGestes(l, c)[1].Ligne.Mesures.Single());
            // Une ville tenue par un autre a un maître ; une ville qui n'a rien fait le dit.
            l.Gestes.Clear(); c.Joueur = null; page = MotsDuLivre.DesGestes(l, c); Assert.AreEqual(("Ce que son maître a fait", "Rien encore."), (page[0].Ligne.Libelle, page[1].Ligne.Libelle));
        }
    }
}
