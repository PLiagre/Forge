using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using NUnit.Framework;

namespace Forge.Montagne.Tests
{
    // Les lignes des pages de la ville, écrites d'après la réponse du service (`jeu/sim/tests/test_livre.py` prouve que c'est la sienne) : chaque nombre
    // est le sien et porte son unité, chaque code du monde a ses mots et son icône, et une ligne qui dit mener quelque part y mène.
    public sealed class LivreDeLaCiteTests
    {
        static LivreLu Livre => VilleFigee.Livre(); static CiteLue Cite => VilleFigee.Cite();

        [Test]
        public void Chaque_ligne_se_dit_au_joueur_et_mene_ou_elle_dit()
        {
            var l = Livre; int lignes = 0, menees = 0; foreach (var page in new[] { MotsDuLivre.DesMetiers(l), MotsDuLivre.DeLaHalle(l), MotsDuLivre.DesMatieres(l), MotsDuLivre.DuPanier(l), MotsDuLivre.DuGrenier(l), MotsDuLivre.DesPromesses(VilleFigee.Plan().Attendu), MotsDuLivre.DesEaux(l.Plan), MotsDuLivre.DesPires(l.Plan), MotsDuLivre.DesMalheurs(l.Plan), MotsDuLivre.DesGestes(l, Cite) })
            {
                Assert.IsNotEmpty(page); CollectionAssert.AllItemsAreUnique(page.Where(d => d.Cle != null).Select(d => d.Cle)); LignesLues.Lire(page);
                foreach (var d in page) { lignes++; Assert.AreEqual(d.Lieux.Count > 0, d.Phrase != null, d.Libelle); if (d.Lieux.Count > 0) { menees++; Assert.IsNotNull(d.Cle, d.Libelle); } if (d.EnTete) Assert.IsNull(d.Icone); else Assert.IsNotNull(SocleInterface.Planche(d.Icone), d.Libelle); }
            }
            Assert.Greater(lignes, 35); Assert.Greater(menees, 25);
        }

        [Test]
        public void Les_metiers_disent_leurs_bras_et_ce_qui_les_arrete()
        {
            var l = Livre; var page = MotsDuLivre.DesMetiers(l); Assert.AreEqual(l.Bras.Count + 1, page.Count, "un métier par ligne, sous leurs colonnes"); Assert.IsTrue(page[0].EnTete); var fours = l.Bras.Single(b => b.Metier == "boulangers"); var dite = page.Trouver("metier:boulangers");
            CollectionAssert.AreEqual(new[] { fours.Ateliers + " lieux", fours.Foyers + " foyers", fours.Bras + " bras" }, dite.Mesures); Assert.Greater(fours.Ateliers - fours.Ouverts, 1); Assert.AreEqual("Hier, " + (fours.Ateliers - fours.Ouverts) + " lieux sont restés fermés : faute de farine.", dite.Faute); Assert.AreEqual("Mène au premier de ses " + fours.Lieux.Count + " lieux ; cliquez encore pour le suivant.", dite.Phrase);
            var moulin = page.Trouver("metier:meuniers"); Assert.AreEqual("La ville y prête 1 foyer de paysans.", moulin.Note); Assert.IsNull(moulin.Faute); Assert.AreEqual("1 lieu", moulin.Mesures[0]); Assert.AreEqual("Y mène : Moulin de la Leysse.", moulin.Phrase); StringAssert.Contains("trop peu de chalands", page.Trouver("metier:marchands").Faute);
            var champs = page.Trouver("metier:paysans"); Assert.IsNull(champs.Phrase); Assert.AreEqual(TexteDuMonde.Nombre(l.Bras.Single(b => b.Metier == "paysans").Personnes) + " personnes", champs.Mesures[2]); Assert.AreEqual("3 chantiers", page.Trouver("metier:ouvriers").Mesures[0]);
            // Les malades sont comptés en personnes, sans foyer ni atelier.
            var malades = l.Bras.Single(b => b.Metier == "malades"); var alites = page.Trouver("metier:malades"); Assert.Greater(malades.Personnes, 0); CollectionAssert.Contains(alites.Mesures, TexteDuMonde.Nombre(malades.Personnes) + " personnes"); CollectionAssert.DoesNotContain(alites.Mesures, "0 foyer");
            // Un seul lieu fermé s'accorde ; ce qui ferme un atelier a toujours ses mots.
            fours.Ouverts = fours.Ateliers - 1; Assert.AreEqual("Hier, 1 lieu est resté fermé : faute de farine.", MotsDuLivre.DesMetiers(l).Trouver("metier:boulangers").Faute); var arrets = new[] { "halle_pleine", "sans_matiere", "sans_bras", "hors_les_murs", "sans_chalands", "autre" }.Select(a => MotsDuLivre.Faute(a, "farine", "pain")).ToArray(); CollectionAssert.AllItemsAreUnique(arrets);
        }

        // Une ligne par point d'eau, de la plus sale à la plus claire ; une eau sale dit qui la salit d'abord, une eau claire non.
        [Test]
        public void Les_eaux_disent_ce_qui_les_salit()
        {
            var eaux = Livre.Plan.Eaux; var page = MotsDuLivre.DesEaux(Livre.Plan); CollectionAssert.AreEqual(eaux.Select(e => e.Nom), page.Select(l => l.Libelle)); int sales = 0;
            for (int i = 0; i < eaux.Count; i++)
            {
                CollectionAssert.AreEqual(new[] { eaux[i].Mot, MotsDuLivre.Compter(eaux[i].Habitants, "habitant", "habitants") }, page[i].Mesures); Assert.AreEqual(eaux[i].Classe >= 2, page[i].Cause != null, eaux[i].Nom); if (page[i].Cause == null) continue; sales++;
                var s = eaux[i].Souillent[0]; Assert.AreEqual((s.Nom, SignesDeLaVille.Usage(s.Usage), s.Lieux.Count), (page[i].Cause.Libelle, page[i].Cause.Icone, page[i].Cause.Lieux.Count)); StringAssert.Contains(MotsDuLivre.Centieme(s.Part), LignesLues.Lire(page[i].Cause));
            }
            Assert.Greater(sales, 1); Assert.Greater(eaux.Count, sales);
        }

        [Test]
        public void La_halle_dit_ce_qui_passe_ce_qui_manque_et_pourquoi()
        {
            var l = Livre; var page = MotsDuLivre.DeLaHalle(l); var pain = l.Biens.Single(b => b.Bien == "pain"); var dit = page.Trouver("bien:pain"); CollectionAssert.AreEqual(new[] { "0 kg", TexteDuMonde.Masse(pain.EntreKg), TexteDuMonde.Masse(pain.SortKg), "47\u00A0%" }, dit.Mesures);
            Assert.AreEqual("Il en manque : trop peu de moulins. Il y faudrait " + pain.Cause.FoyersDePlus + " foyers de plus.", dit.Faute); Assert.AreSame(pain.Cause.Lieux, dit.Lieux, "un bien qui manque mène au maillon qui le retient"); StringAssert.StartsWith("Se mange dans la journée", dit.Note);
            var planches = page.Trouver("bien:planches"); Assert.AreEqual("Il en manquait hier ; de quoi y pourvoir attend à la halle.", planches.Faute); var pourvues = l.Biens.Single(b => b.Bien == "planches"); Assert.Greater(pourvues.Couverture, 0.9); Assert.AreEqual(MotsDuLivre.Centieme(pourvues.Couverture), planches.Mesures[3]); var cause = pourvues.Cause; pourvues.Cause = null; Assert.IsNull(MotsDuLivre.DeLaHalle(l).Trouver("bien:planches").Faute, "un bien qui ne manque pas n'a pas de faute"); pourvues.Cause = cause; Assert.IsNull(page.Trouver("bien:farine").Mesures[3], "la farine ne se partage pas : elle attend le four");
            Assert.IsTrue(page[0].EnTete); Assert.AreEqual("Depuis 30 jours", page[0].Libelle); CollectionAssert.AreEqual(new[] { "En halle", "Entré", "Sorti", "Pourvus" }, page[0].Mesures); Assert.AreEqual((float)pain.Couverture, dit.Part, "la jauge dit les habitants pourvus"); page = MotsDuLivre.DesMatieres(l); CollectionAssert.AreEqual(new[] { "En halle", "Entré", "Sorti" }, page[0].Mesures); Assert.AreEqual(l.Matieres.Count + 1, page.Count);
            var peaux = l.Matieres.Single(m => m.Matiere == "peaux"); StringAssert.EndsWith(" ; " + MotsDuLivre.Peser(peaux.DonneKgParJour) + " par jour au plus.", page.Trouver("matiere:peaux").Note); StringAssert.DoesNotContain("par jour", page.Trouver("matiere:fer").Note); Assert.IsNull(page.Trouver("matiere:fer").Faute);
            l.Matieres.Single(m => m.Matiere == "fer").Epuisee = l.Matieres.Single(m => m.Matiere == "fer").Manque = true; Assert.AreEqual("Il n'y en a plus, et des ateliers l'attendent.", MotsDuLivre.DesMatieres(l).Trouver("matiere:fer").Faute);
            // Chaque raison du monde a ses mots, et presque plein n'est pas plein.
            var raisons = new[] { "sans_atelier", "trop_peu", "en_route", "sans_matiere", "sans_bras", "hors_les_murs", "autre" }.Select(a => MotsDuLivre.Manque(new CauseDuLivre { Usage = "forge", Arret = a, Matiere = a == "sans_matiere" ? "fer" : null, FoyersDePlus = 7 }, l)).ToArray(); CollectionAssert.AllItemsAreUnique(raisons); foreach (string r in raisons) LignesLues.Propre(r); StringAssert.Contains("pas assez de fer pour les forges", raisons[3]); Assert.AreEqual("99\u00A0%", MotsDuLivre.Centieme(0.9999)); Assert.AreEqual("100\u00A0%", MotsDuLivre.Centieme(1));
        }

        [Test]
        public void Le_grain_dit_ses_mouvements_et_la_faim()
        {
            var l = Livre; List<LigneDite> grain = MotsDuLivre.DuPanier(l), grenier = MotsDuLivre.DuGrenier(l); foreach (var (page, prefixe, postes) in new[] { (grain, "panier:", l.Panier.Postes), (grenier, "grenier:", l.Grenier.Postes) }) { Assert.IsTrue(page[1].EnTete); Assert.AreEqual(postes.Count + 2, page.Count); foreach (var p in postes) { var d = page.Trouver(prefixe + p.Poste); Assert.AreNotEqual("Autre", d.Libelle, p.Poste); Assert.AreEqual((p.Kg > 0 ? "+" : "") + MotsDuLivre.Peser(p.Kg), d.Mesures[0]); Assert.AreEqual(p.Kg > 0 ? Ton.Bon : Ton.Mauvais, d.Ton); } }
            var panier = grain.Trouver("panier"); Assert.AreEqual("De quoi manger " + (int)l.Panier.ReserveJours + " jours.", panier.Note); Assert.AreEqual((int)l.Panier.ReserveJours + " jours de vivres", panier.Mesures[1]); Assert.IsNull(panier.Faute); Assert.AreEqual(TexteDuMonde.Masse(l.Grenier.StockKg), grenier.Trouver("grenier").Mesures[0]); Assert.IsNull(grenier.Trouver("grenier").Note);
            // Tout ce qui fait entrer ou sortir du grain dans le moteur a ses mots.
            List<MouvementDuLivre> Tous(double kg, params string[] postes) => postes.Select(p => new MouvementDuLivre { Poste = p, Kg = kg, Lieux = new List<LieuDuLivre>() }).ToList(); l.Panier.Postes = Tous(-3, "recolte", "villages", "ventes", "salaires", "secours", "commerce", "moulins", "repas", "levee", "droits", "departs", "guerre", "gestes", "pertes", "feux"); l.Grenier.Postes = Tous(3, "levees", "droits", "commerce", "salaires", "pertes", "gestes", "guerre", "repas", "departs", "recolte", "feux");
            l.Panier.ReserveJours = 0.4; l.Panier.FaimJours = 3; l.Panier.DetteJours = 1.5; l.Grenier.StockKg = 5000; l.Grenier.ReserveKg = 49000; grain = MotsDuLivre.DuPanier(l); grenier = MotsDuLivre.DuGrenier(l); foreach (var page in new[] { grain, grenier }) { LignesLues.Lire(page); Assert.IsFalse(page.Any(d => d.Libelle == "Autre")); CollectionAssert.AllItemsAreUnique(page.Select(d => d.Libelle)); }
            panier = grain.Trouver("panier"); Assert.AreEqual("moins d'un jour de vivres", panier.Mesures[1]); Assert.AreEqual("Pas de quoi manger un jour.", panier.Note); Assert.AreEqual("Tout le bourg a faim depuis 3 jours, et il manque à chacun 2 jours de grain.", panier.Faute); Assert.AreEqual("réserve de 49,0 t", grenier.Trouver("grenier").Mesures[1]); Assert.AreEqual("Les chantiers en laissent 49,0 t : sa réserve.", grenier.Trouver("grenier").Note); Assert.AreEqual("La réserve n'y est pas : les chantiers attendent.", grenier.Trouver("grenier").Faute);
        }

        [Test]
        public void Ce_que_la_ville_a_fait_seule_se_raconte()
        {
            var l = Livre; var c = Cite; var page = MotsDuLivre.DesGestes(l, c); Assert.AreEqual("Ce que les syndics ont fait", MotsDuLivre.DeQui(c)); Assert.AreEqual(l.Gestes.Count, page.Count); var dit = page[0]; Assert.AreEqual(("Bâtir : logis", "hier", "Elle avait brûlé."), (dit.Libelle, dit.Mesures.Single(), dit.Note)); int m = l.Gestes.FindIndex(x => x.Usage == "moulin"); dit = page[m];
            Assert.AreEqual(("Bâtir : moulin", "il y a " + l.Gestes[m].IlYAJours + " jours", "Pour le bien qui manquait le plus."), (dit.Libelle, dit.Mesures.Single(), dit.Note)); Assert.IsNull(dit.Faute); Assert.AreEqual("Mène à cette maison.", dit.Phrase);
            GesteDuLivre Geste(string quoi, string regle = null) => new GesteDuLivre { Geste = quoi, Regle = regle, Lot = -1, Kg = -1, Reserve = -1, Lieux = new List<LieuDuLivre>() };
            string Dire(GesteDuLivre x) { l.Gestes = new List<GesteDuLivre> { x }; var d = MotsDuLivre.DesGestes(l, c).Single(); LignesLues.Lire(d); Assert.IsNotNull(SocleInterface.Planche(d.Icone)); return d.Libelle; }
            var consigne = Geste("donner_une_consigne", "metier_du_bien_qui_manque"); consigne.DAbord = "forge"; Assert.AreEqual("Consigne : forge d'abord", Dire(consigne)); consigne.DAbord = ""; Assert.AreEqual("Consigne : aucun métier d'abord", Dire(consigne)); consigne.Reserve = 60; Assert.AreEqual("Consigne : garder 60 jours de grain", Dire(consigne)); consigne.Reserve = 0; Assert.AreEqual("Consigne : aucune réserve", Dire(consigne));
            var secours = Geste("ouvrir_grenier", "secours_apres_faim"); secours.Kg = 12000; Assert.AreEqual("Ouvrir le grenier : 12,0 t", Dire(secours)); var murs = Geste("agrandir_la_ville", "enceinte_quand_le_grenier_deborde"); murs.Ouvrage = ClientCite.ENCEINTE; Assert.AreEqual("Agrandir les murs", Dire(murs)); murs.Ouvrage = ClientCite.FORTERESSE; Assert.AreEqual("Agrandir le château", Dire(murs));
            var puits = Geste("batir_sur_un_lot", "puits_ou_l_eau_est_loin"); puits.Usage = ClientCite.PUITS; Assert.AreEqual("Creuser un puits", Dire(puits)); var refuse = Geste("amenager_une_maison"); refuse.Usage = "four"; refuse.Refus = "tick 33 : cellule 10433"; refuse.IlYAJours = 1; Assert.AreEqual("Aménager : four", Dire(refuse)); Assert.AreEqual("Refusé par le monde.", MotsDuLivre.DesGestes(l, c)[0].Faute); Assert.AreEqual("hier", MotsDuLivre.DesGestes(l, c)[0].Mesures.Single());
            // Une ville tenue par un autre a un maître.
            l.Gestes.Clear(); c.Joueur = null; Assert.IsEmpty(MotsDuLivre.DesGestes(l, c)); Assert.AreEqual("Ce que son maître a fait", MotsDuLivre.DeQui(c)); c.Joueur = "un autre"; Assert.AreEqual("Ce que son maître a fait", MotsDuLivre.DeQui(c));
        }
    }
}
