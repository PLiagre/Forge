using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne.Tests
{
    // Les pages de la ville au volet, remplies des réponses de Chambéry, sans service ni décor : chacune tient à l'écran, écrit ce que le monde sert, et chaque geste part tel que le monde le lirait.
    public sealed class PagesDeLaVilleTests
    {
        const string JOUEUR = "grande-12"; static readonly string[] IDENTIFIANTS = { JOUEUR, "puissance-20", "10433" };
        GameObject objet; Camera camera; RenderTexture ecran; RectTransform toile; Volet volet; PagesDeLaVille pages; MainDansLaVille main; readonly List<string> gestes = new List<string>();

        [SetUp] public void Ouvrir()
        {
            camera = new GameObject("Caméra de contrôle").AddComponent<Camera>(); ecran = new RenderTexture(1920, 1080, 0); camera.targetTexture = ecran; objet = new GameObject("Toile de contrôle", typeof(RectTransform), typeof(Canvas), typeof(GraphicRaycaster));
            var c = objet.GetComponent<Canvas>(); c.renderMode = RenderMode.ScreenSpaceCamera; c.worldCamera = camera; c.planeDistance = 1; toile = (RectTransform)objet.transform; Canvas.ForceUpdateCanvases();
            main = new MainDansLaVille { Suivre = (cle, lieux) => gestes.Add("suivre " + cle + " " + lieux.Count), Viser = (ouvrage, lot) => gestes.Add("viser " + ouvrage + " " + lot), Passant = cle => gestes.Add("passant " + cle), Choisir = usage => gestes.Add("choisir " + usage), Ordonner = () => gestes.Add("ordonner"), Consigner = (json, nom) => gestes.Add(json), Ouvrir = page => gestes.Add("ouvrir " + page) };
        }
        [TearDown] public void Fermer() { camera.targetTexture = null; UnityEngine.Object.DestroyImmediate(objet); UnityEngine.Object.DestroyImmediate(camera.gameObject); UnityEngine.Object.DestroyImmediate(ecran); gestes.Clear(); }

        // ---------- Les aides ----------

        void Montrer(EtatDeLaVille v, Func<PagesDeLaVille, Page> laquelle, string onglet = null)
        {
            if (volet != null && volet.Cadre != null) { UnityEngine.Object.DestroyImmediate(volet.Cadre.gameObject); UnityEngine.Object.DestroyImmediate(volet.Rail.gameObject); }
            pages = new PagesDeLaVille(v, main); var page = laquelle(pages); volet = new Volet(toile, new[] { page }); volet.Montrer(page); if (onglet != null) { volet.Choisir(page.Onglets.ToList().FindIndex(o => o.Nom == onglet)); Assert.AreEqual(onglet, volet.OngletMontre.Nom); }
        }
        void Page(EtatDeLaVille v, string page, string onglet = null) => Montrer(v, p => p.Pages.Single(x => x.Nom == page), onglet ?? page);
        void Choix(EtatDeLaVille v, string onglet = null) => Montrer(v, p => p.Choisie, onglet);
        Button Bouton(string nom) { var b = volet.Cadre.GetComponentsInChildren<Button>(false).Where(x => x.name == nom).ToArray(); Assert.AreEqual(1, b.Length, "« " + nom + " » parmi " + string.Join(", ", volet.Cadre.GetComponentsInChildren<Button>(false).Select(x => x.name))); return b[0]; }
        string Bulle(string nom) => volet.Cadre.GetComponentsInChildren<Infobulle>(false).First(i => i.name == nom).Phrase;
        // Clique, et rend le geste parti.
        string Cliquer(string nom) { var b = Bouton(nom); Assert.IsTrue(b.interactable, "« " + nom + " » est éteint : " + Bulle(nom)); gestes.Clear(); b.onClick.Invoke(); return gestes.Single(); }
        void Eteint(string nom, string raison) { Assert.IsFalse(Bouton(nom).interactable, nom); StringAssert.Contains(raison, Bulle(nom)); }
        bool Montre(string texte) => DefautsDeLEcran.Textes(volet.Cadre).Any(t => t.text == texte);
        // Les textes d'une ligne, de gauche à droite.
        string[] Ligne(string nom) => DefautsDeLEcran.Textes(volet.Cadre).Where(t => t.transform.parent.name == nom).OrderBy(t => t.rectTransform.anchoredPosition.x).Select(t => t.text).ToArray();
        void Tient()
        {
            CollectionAssert.IsEmpty(DefautsDeLEcran.Tous(toile, IDENTIFIANTS)); CollectionAssert.IsEmpty(DefautsDeLEcran.Coupes(toile).Where(c => !c.EndsWith(PagesDeLaVille.ATTENTE)), "un nombre ou un nom coupé"); Assert.Greater(DefautsDeLEcran.Textes(volet.Cadre).Count(), 2, "la page n'écrit rien");
            Assert.LessOrEqual(volet.Cadre.sizeDelta.y, toile.rect.height - Volet.Y - Volet.BAS, "le volet sort de l'écran"); foreach (var t in DefautsDeLEcran.Textes(volet.Cadre)) if (!t.text.All(c => char.IsDigit(c) || c == '\u00A0')) Assert.IsNull(TexteDuMonde.SansUnite(System.Text.RegularExpressions.Regex.Replace(t.text, "Les murs de 1400|étape [0-9]+ sur [0-9]+", "")), t.text); // un compte seul est nommé par sa ligne
        }

        // ---------- Chaque page ----------

        static IEnumerable<string> ONGLETS => GalerieDeLaVille.Onglets.Select(o => o.page + " / " + o.onglet);
        static IEnumerable<string> CHOIX => GalerieDeLaVille.CHOIX.Select(c => c.nom);
        void Nommee(EtatDeLaVille v, string nom) { var deux = nom.Split(new[] { " / " }, StringSplitOptions.None); Page(v, deux[0], deux[1]); }

        [TestCaseSource(nameof(ONGLETS))] public void Une_page_tient_dans_son_volet(string nom) { var v = VilleFigee.Etat(); v.Jugee = VilleFigee.Forge(v); Nommee(v, nom); Tient(); }
        [TestCaseSource(nameof(CHOIX))] public void Ce_que_le_joueur_choisit_tient_dans_son_volet(string nom) { var (_, etat, onglet) = GalerieDeLaVille.CHOIX.Single(c => c.nom == nom); Choix(etat(), onglet); Tient(); }

        // Tant que le monde n'a rien servi, une page le dit ; s'il ne répond plus, elle dit pourquoi, et garde ce qu'elle savait.
        [TestCaseSource(nameof(ONGLETS))] public void Une_page_sans_lecture_le_dit(string nom)
        {
            Nommee(new EtatDeLaVille(), nom); Assert.IsTrue(Montre(PagesDeLaVille.ATTENTE), string.Join(" | ", DefautsDeLEcran.Textes(toile).Select(t => t.text))); if (nom.StartsWith(PagesDeLaVille.VILLE) || nom.StartsWith(PagesDeLaVille.TRAVAUX)) return;
            const string PANNE = "le monde n'est pas joignable"; Nommee(new EtatDeLaVille { SansLivre = PANNE, SansPlan = PANNE }, nom); Assert.IsTrue(Montre(TexteDuMonde.Absence(PANNE)), string.Join(" | ", DefautsDeLEcran.Textes(toile).Select(t => t.text)));
            var v = VilleFigee.Etat(); v.SansLivre = v.SansPlan = PANNE; Nommee(v, nom); Assert.IsTrue(Montre("Ne suit plus le monde. " + TexteDuMonde.Absence(PANNE))); Assert.Greater(DefautsDeLEcran.Textes(volet.Cadre).Count(), 4);
        }

        [Test] public void La_ville_dit_ses_gens_ses_ouvrages_et_ses_reserves()
        {
            var v = VilleFigee.Etat(); var c = v.Cite; Page(v, PagesDeLaVille.VILLE); Assert.IsTrue(Montre("Chambéry")); Assert.IsTrue(Montre(TexteDuMonde.Nombre(c.Habitants))); Assert.IsTrue(Montre(TexteDuMonde.Nombre(c.Foyers) + " foyers")); Assert.Greater(v.Malades, 1); CollectionAssert.AreEqual(new[] { "Au lit, de fièvre", TexteDuMonde.Nombre(v.Malades) + " malades" }, Ligne("Au lit, de fièvre"));
            CollectionAssert.AreEqual(new[] { "Maisons brûlées", "1 ruine" }, Ligne("Maisons brûlées")); StringAssert.Contains("La dernière, il y a " + c.Ruines[0].IlYAJours + " jours.", Bulle("Maisons brûlées")); Assert.AreEqual("suivre ruines 1", Cliquer("Maisons brûlées")); CollectionAssert.AreEqual(new[] { v.Site.NomDeLaForteresse, "étape 1 sur " + v.Site.EtapesDeLaForteresse.Length }, Ligne(v.Site.NomDeLaForteresse)); Assert.AreEqual("viser forteresse -1", Cliquer(v.Site.NomDeLaForteresse)); Assert.AreEqual("viser enceinte -1", Cliquer("Les murs de 1400"));
            CollectionAssert.AreEqual(new[] { "Grain du maître", TexteDuMonde.Masse(c.GrenierKg) }, Ligne("Grain du maître")); StringAssert.Contains(TexteDuMonde.Masse(c.PromisKg), Bulle("Grain du maître")); long libres = v.Site.Lots.Count(v.Libre); Assert.Greater(libres, 100); CollectionAssert.AreEqual(new[] { "Parcelles libres", TexteDuMonde.Nombre(libres) }, Ligne("Parcelles libres")); Assert.AreEqual("ouvrir " + PagesDeLaVille.TRAVAUX, Cliquer("Parcelles libres"));
            foreach (var x in c.Effets) { CollectionAssert.AreEqual(new[] { x.GrandeurDite, TexteDuMonde.Pourcentage(x.Valeur) }, Ligne(x.GrandeurDite)); StringAssert.Contains(x.Nom, Bulle(x.GrandeurDite)); } CollectionAssert.AreEquivalent(new[] { "commerce", "natalite" }, c.Effets.Select(x => x.Grandeur));
            // Sans malheur, la page n'en ouvre pas le chapitre.
            c.Ruines.Clear(); foreach (var l in v.Metiers.Logis) l.Malades = 0; Page(v, PagesDeLaVille.VILLE); Assert.IsFalse(Montre("Malheurs"));
        }

        [Test] public void Les_metiers_et_le_grain_menent_ou_ils_sont()
        {
            var v = VilleFigee.Etat(); var fours = v.Livre.Bras.Single(b => b.Metier == "boulangers"); Page(v, PagesDeLaVille.METIERS); CollectionAssert.AreEqual(new[] { fours.Nom, fours.Foyers + " foyers", fours.Bras + " bras" }, Ligne(fours.Nom)); string dit = Bulle(fours.Nom); StringAssert.Contains(fours.Ateliers + " lieux", dit); StringAssert.Contains("sont restés fermés : faute de farine.", dit); Assert.AreEqual("suivre metier:boulangers " + fours.Lieux.Count, Cliquer(fours.Nom)); Assert.IsFalse(Bouton("Aux champs").interactable, "les champs n'ont pas de lieu où mener");
            var pain = v.Livre.Biens.Single(b => b.Bien == "pain"); Page(v, PagesDeLaVille.METIERS, PagesDeLaVille.HALLE); CollectionAssert.AreEqual(new[] { pain.Nom, MotsDuLivre.Peser(pain.StockKg), MotsDuLivre.Centieme(pain.Couverture) }, Ligne(pain.Nom)); dit = Bulle(pain.Nom); StringAssert.Contains(MotsDuLivre.Peser(pain.EntreKg), dit); StringAssert.Contains("trop peu de moulins", dit); Assert.AreEqual("suivre bien:pain " + pain.Cause.Lieux.Count, Cliquer(pain.Nom));
            Page(v, PagesDeLaVille.GRAIN, PagesDeLaVille.HABITANTS); Assert.IsTrue(Montre(MotsDuLivre.Peser(v.Livre.Panier.StockKg))); Assert.IsTrue(Montre((int)v.Livre.Panier.ReserveJours + " jours de vivres")); v.Livre.Panier.FaimJours = 3; Page(v, PagesDeLaVille.GRAIN, PagesDeLaVille.HABITANTS); Assert.IsTrue(Montre("Tout le bourg a faim depuis 3 jours."));
        }

        // Une vue compte les maisons sous ses quatre mots, comme le monde ; la maison montrée du doigt dit le sien.
        [TestCaseSource(nameof(ONGLETS))] public void Le_plan_compte_les_maisons_mot_par_mot(string nom)
        {
            if (!nom.StartsWith(PagesDeLaVille.PLAN + " / ") || nom.EndsWith(PagesDeLaVille.MALHEURS)) { if (nom.EndsWith(PagesDeLaVille.MALHEURS)) { var tous = VilleFigee.Etat(); Nommee(tous, nom); Assert.IsNull(PagesDeLaVille.VueDe(volet.OngletMontre)); foreach (var l in MotsDuLivre.DesMalheurs(tous.Livre.Plan)) CollectionAssert.AreEqual(new[] { l.Libelle + " : " + l.Mesures[1], l.Mesures[0] }, Ligne(l.Libelle)); tous.Livre.Plan.Incendies.Clear(); tous.Livre.Plan.Fievres.Clear(); Nommee(tous, nom); Assert.IsTrue(Montre("Ni feu ni fièvre encore.")); } return; }
            var v = VilleFigee.Etat(); int lot = VilleFigee.Forge(v); Nommee(v, nom); var q = v.Plan; int k = q.Vues.FindIndex(x => x.Vue == PagesDeLaVille.VueDe(volet.OngletMontre)); Assert.GreaterOrEqual(k, 0); int comptees = 0;
            for (int mot = 0; mot < ClientQuartiers.MOTS; mot++) { int n = q.Maisons.Values.Count(m => m.Classes[k] == mot); comptees += n; CollectionAssert.AreEqual(new[] { q.Vues[k].Mots[mot], TexteDuMonde.Nombre(n) + (n > 1 ? " maisons" : " maison") }, Ligne(q.Vues[k].Mots[mot]).Take(2)); } Assert.AreEqual(q.Maisons.Count, comptees); Assert.IsFalse(Montre("Cette maison"));
            v.Jugee = lot; Nommee(v, nom); Assert.IsTrue(Montre("Cette maison")); CollectionAssert.AreEqual(new[] { "Forge", q.Vues[k].Mots[q.Maisons[lot].Classes[k]] }, Ligne("Forge")); Assert.AreEqual("viser maison " + lot, Cliquer("Forge")); Assert.IsTrue(Montre(MotsDuLivre.Phrase(MotsDuPlan.Mesurer(q.Vues[k].Vue, q.Maisons[lot].Mesures[k], q.Ans))));
            // Le pire mot mène aux maisons qui le portent, et lui seul.
            var pires = v.Livre.Plan.Vues.Single(x => x.Vue == q.Vues[k].Vue); foreach (string mot in q.Vues[k].Mots) { bool mene = volet.Cadre.GetComponentsInChildren<Button>(false).Any(b => b.name == mot && b.interactable); Assert.AreEqual(mot == q.Vues[k].Mots[pires.Pire], mene, mot); } Assert.AreEqual("suivre vue:" + q.Vues[k].Vue + " " + pires.Lieux.Count, Cliquer(q.Vues[k].Mots[pires.Pire]));
        }

        // ---------- Les consignes ----------

        [Test] public void Chaque_consigne_part_comme_le_monde_la_lit()
        {
            var v = VilleFigee.Etat(); var l = v.Livre; v.Cite.Joueur = v.Cite.Maitre = JOUEUR; long ici = v.Cite.CellId; Page(v, PagesDeLaVille.CONSIGNES); foreach (var (valeur, nom) in l.DAbord.Choix) Assert.AreEqual(ClientLivre.ServirDAbord(JOUEUR, ici, valeur), Cliquer(nom)); Assert.AreEqual(7, l.DAbord.Choix.Count);
            Assert.AreEqual(30, l.Reserve.Voulu); Assert.AreEqual(ClientLivre.Garder(JOUEUR, ici, 60), Cliquer(PagesDeLaVille.PLUS)); Assert.AreEqual(ClientLivre.Garder(JOUEUR, ici, 10), Cliquer(PagesDeLaVille.MOINS)); StringAssert.Contains("60 jours de grain", Bulle(PagesDeLaVille.PLUS));
            // Un soin se retire ou s'ajoute aux autres ; deux clics de suite s'ajoutent, sans attendre que le monde ait répondu au premier.
            var confies = l.Syndics.Voulu.ToList(); CollectionAssert.AreEqual(new[] { "ateliers", "maisons", "secours" }, confies); Assert.AreEqual(ClientLivre.Confier(JOUEUR, ici, new List<string> { "maisons", "secours" }), Cliquer("Les ateliers")); Assert.AreEqual(ClientLivre.Confier(JOUEUR, ici, new List<string> { "maisons", "ouvrages", "secours" }), Cliquer("Les murs et le château"));
            l.Reserve.Demain = 0; Page(v, PagesDeLaVille.CONSIGNES); Eteint(PagesDeLaVille.MOINS, "Il n'y en a pas."); l.Reserve.Demain = l.Reserve.Choix.Last(); Page(v, PagesDeLaVille.CONSIGNES); Eteint(PagesDeLaVille.PLUS, "C'est la plus grande."); foreach (var g in l.Gestes) Assert.IsTrue(volet.Cadre.GetComponentsInChildren<Button>(false).Any(b => b.name.StartsWith("geste:" + g.Tick + ":")));
            l.Gestes.Clear(); Page(v, PagesDeLaVille.CONSIGNES); Assert.IsTrue(Montre("Rien encore."));
        }

        // Une ville sans maître à soi se regarde, et ne prend aucun ordre.
        [Test] public void La_ville_d_un_autre_ne_prend_aucun_ordre()
        {
            foreach (var (joueur, raison) in new[] { (null, "Choisissez d'abord une terre, depuis la carte."), ("grande-3", "Cette ville a un autre maître.") })
            {
                var v = VilleFigee.Etat(); v.Cite.Joueur = joueur; Page(v, PagesDeLaVille.CONSIGNES); Assert.IsTrue(Montre(raison)); foreach (string nom in new[] { "Meuniers", "Les ateliers", PagesDeLaVille.PLUS }) Eteint(nom, raison); VilleFigee.Choisir("accepte", v); Assert.IsNull(v.Sujet, "rien à chiffrer"); Choix(v); Assert.IsTrue(Montre(raison)); Assert.IsFalse(volet.Cadre.GetComponentsInChildren<Button>(false).Any(b => b.name == MotsDesTravaux.BATIR || b.name == "Logis"));
            }
        }

        // ---------- Les travaux ----------

        [Test] public void Les_travaux_disent_ce_qui_monte_et_ce_qui_attend()
        {
            var v = VilleFigee.Etat(); var c = v.Cite; c.Chantiers[2].Arret = "sans_grain"; Page(v, PagesDeLaVille.TRAVAUX); Assert.AreEqual(4, c.Chantiers.Count);
            foreach (var x in c.Chantiers) { string nom = MotsDesTravaux.Nommer(x, c, v.Site); CollectionAssert.AreEqual(new[] { nom, x.Arret == null ? TexteDuMonde.Jours(x.JoursRestants) : "arrêté" }, Ligne(nom)); StringAssert.Contains(x.Arret == null ? x.EtapeDite : "le grenier n'a plus de quoi payer", Bulle(nom)); Assert.AreEqual("viser " + x.Ouvrage + " " + x.Lot, Cliquer(nom)); }
            Assert.AreEqual("Château : l'enceinte", MotsDesTravaux.Nommer(c.Chantiers.Single(x => x.Ouvrage == ClientCite.FORTERESSE), c, v.Site)); CollectionAssert.AreEqual(new[] { "Maison", "dès demain" }, Ligne("Maison")); Assert.AreEqual("viser maison " + c.Promis[0].lot, Cliquer("Maison")); Assert.AreEqual("viser forteresse -1", Cliquer(PagesDeLaVille.CHATEAU)); Assert.AreEqual("viser enceinte -1", Cliquer(PagesDeLaVille.MURS)); v.Construit = true; Page(v, PagesDeLaVille.TRAVAUX); Assert.IsFalse(Bouton("Parcelles libres").interactable, "on y est déjà");
            c.Chantiers.Clear(); c.Promis.Clear(); Page(v, PagesDeLaVille.TRAVAUX); Assert.IsTrue(Montre("Aucun chantier."));
        }

        [Test] public void Une_parcelle_offre_chaque_usage_et_dit_ce_qu_il_coute()
        {
            var v = VilleFigee.Choisir("atelier"); var d = v.Devis; Choix(v); Assert.IsTrue(Montre("Parcelle libre")); Assert.IsTrue(Montre("Bâtir une forge")); CollectionAssert.AreEquivalent(new[] { "Bâtir une forge", d.Jours + " jours", TexteDuMonde.Masse(d.GrainKg) }, DefautsDeLEcran.Textes(Bouton(MotsDesTravaux.BATIR).transform).Select(t => t.text)); StringAssert.Contains(MotsDuLivre.Phrase(d.Dit), Bulle(MotsDesTravaux.BATIR)); Assert.AreEqual("ordonner", Cliquer(MotsDesTravaux.BATIR));
            foreach (var (code, nom) in v.Cite.Usages) Assert.AreEqual("choisir " + code, Cliquer(nom)); Assert.AreEqual(10, v.Cite.Usages.Count); StringAssert.Contains("Habitants pourvus", Bulle("Four")); CollectionAssert.AreEqual(new[] { "Four", "pain " + MotsDuLivre.Centieme(v.Metiers.Biens.Find(b => b.Bien == "pain").Couverture) }, Ligne("Four")); CollectionAssert.AreEqual(new[] { "Scierie", "planches" }, Ligne("Scierie"), "la ville n'en manque pas"); CollectionAssert.AreEqual(new[] { "Logis" }, Ligne("Logis"));
            // Un état trop long pour sa carte laisse la place à ce qu'il a de plus court.
            v.Metiers.Biens.Find(b => b.Bien == "planches").Couverture = .64; Choix(v); CollectionAssert.AreEqual(new[] { "Scierie", "64\u00A0%" }, Ligne("Scierie")); Tient();
            // Le joueur vient d'en choisir un autre : l'ordre attend son devis, et les lignes gardent leur place sans leurs nombres.
            v.Choisir("tannerie"); volet.Recrire(); volet.Afficher(); Eteint(MotsDesTravaux.BATIR, PagesDeLaVille.ATTENTE); Assert.IsTrue(Montre("Bâtir une tannerie")); CollectionAssert.AreEqual(new[] { "Durée", "…" }, Ligne("Durée")); v.Devis = VilleFigee.Devis("salissant"); volet.Recrire(); volet.Afficher(); CollectionAssert.AreEqual(new[] { "Durée", v.Devis.Jours + " jours" }, Ligne("Durée")); Assert.IsTrue(Bouton(MotsDesTravaux.BATIR).interactable);
            v.EnChemin = true; volet.Recrire(); volet.Afficher(); Eteint(MotsDesTravaux.BATIR, "Un ordre est en chemin.");
        }

        [Test] public void Un_refus_eteint_l_ordre_et_dit_pourquoi()
        {
            var v = VilleFigee.Choisir("sans_grain"); string non = MotsDesTravaux.Refus(v.Devis.Refus); Choix(v); Eteint(MotsDesTravaux.BATIR, non); Assert.IsTrue(Montre(non)); Assert.IsTrue(Montre("Coût"), "ce qu'il faudrait se lit quand même"); v.Devis = VilleFigee.Devis("sans_place"); Choix(v); Assert.IsTrue(Montre("Impossible : un chantier y est déjà ouvert.")); Assert.IsFalse(Montre("Coût"), "le monde n'a rien chiffré"); v.Devis = null; v.SansDevis = "le monde n'est pas joignable"; Choix(v); Assert.IsTrue(Montre(TexteDuMonde.Absence(v.SansDevis))); Assert.IsFalse(Bouton(MotsDesTravaux.BATIR).interactable);
        }

        // Le château et les murs disent leurs étapes ; quand tout est debout, plus rien ne s'ordonne.
        [Test] public void Un_ouvrage_dit_ses_etapes()
        {
            var v = VilleFigee.Choisir("ouvrage"); Choix(v); CollectionAssert.AreEqual(new[] { "Les murs de 1400", "debout" }, Ligne("Les murs de 1400")); CollectionAssert.AreEqual(new[] { v.Site.Enceintes[1].Nom, "à bâtir" }, Ligne(v.Site.Enceintes[1].Nom)); Assert.IsTrue(Montre("Agrandir les murs")); Assert.AreEqual("ordonner", Cliquer(MotsDesTravaux.AGRANDIR)); v.Cite.Enceinte = v.Site.Enceintes.Count; Choix(v); Assert.IsFalse(volet.Cadre.GetComponentsInChildren<Button>(false).Any(b => b.name == MotsDesTravaux.AGRANDIR));
            v = VilleFigee.Etat(); v.Viser((ClientCite.FORTERESSE, -1)); Choix(v); CollectionAssert.AreEqual(new[] { "debout", "en chantier", "plus tard", "plus tard", "plus tard" }, v.Site.EtapesDeLaForteresse.Select(e => Ligne(e)[1])); Assert.IsTrue(Montre(MotsDuLivre.Centieme(v.Chantier.Part)));
        }

        // Les murs qu'un assaut a abîmés se disent, les pires d'abord, et un seul ordre les répare tous ; quand tout tient, rien ne s'ordonne.
        [Test] public void Les_murs_abimes_se_disent_et_se_reparent()
        {
            const string MUR = "Mur, près de : Porte Reine"; var v = VilleFigee.Choisir("reparation"); Assert.IsNotNull(v.Chantier, "le monde y travaille"); Choix(v); Assert.IsTrue(Montre(MotsDuLivre.Centieme(v.Chantier.Part))); v.Cite.Chantiers.RemoveAll(x => x.Ouvrage == ClientCite.REPARATION);
            Page(v, PagesDeLaVille.TRAVAUX); CollectionAssert.AreEqual(new[] { MUR, "percé" }, Ligne(MUR)); CollectionAssert.AreEqual(new[] { "Porte Reine", "entamée" }, Ligne("Porte Reine")); StringAssert.Contains("il y a 2 jours. Il en tient encore 40", Bulle("Porte Reine")); Assert.AreEqual("viser reparation -1", Cliquer(MUR));
            Choix(v); Assert.IsTrue(Montre("Murs abîmés")); Assert.IsTrue(Montre("Réparer les murs")); CollectionAssert.AreEqual(new[] { "Pierre à tirer", TexteDuMonde.Masse(v.Devis.PierreKg) }, Ligne("Pierre à tirer")); Assert.AreEqual("ordonner", Cliquer(MotsDesTravaux.REPARER));
            v.Cite.Degats.Clear(); Choix(v); Assert.IsTrue(Montre("Les murs et les portes tiennent.")); Assert.IsFalse(volet.Cadre.GetComponentsInChildren<Button>(false).Any(b => b.name == MotsDesTravaux.REPARER)); Page(v, PagesDeLaVille.TRAVAUX); Assert.IsFalse(Montre("Murs abîmés"));
        }

        // ---------- Ce qu'on a choisi ----------

        [Test] public void Une_maison_dit_ses_habitants_et_sa_place()
        {
            var v = VilleFigee.Etat(); int lot = VilleFigee.Forge(v); long cle = VilleFigee.Passant(v); v.Viser((ClientCite.MAISON, lot)); Choix(v, PagesDeLaVille.HABITANTS); var servie = v.Metiers.Logis.Find(l => l.Lot == lot); Assert.IsTrue(Montre("Forge")); Assert.IsTrue(Montre(servie.Foyers * 5 + " habitants")); Assert.IsTrue(Montre(servie.Foyers + " foyers")); CollectionAssert.AreEqual(new[] { "Dehors à cette heure", "2" }, Ligne("Dehors à cette heure")); CollectionAssert.AreEqual(new[] { "Forgeron", "Porte des outils à la halle" }, Ligne("Forgeron")); Assert.AreEqual("passant " + cle, Cliquer("Forgeron"));
            v.Suivre(cle); Assert.IsNull(v.Cible); Choix(v); Assert.IsTrue(Montre("Forgeron")); CollectionAssert.AreEqual(new[] { "À cette heure", "Porte des outils à la halle" }, Ligne("À cette heure")); Assert.AreEqual("suivre logis 1", Cliquer("Vit " + MotsDesTravaux.Quartier(v.Site, v.Site.Lots[lot]))); v.Suivre(-5); Choix(v); Assert.IsTrue(Montre("On l'a perdu de vue."));
            // Sa place : chaque mot d'aujourd'hui, et celui d'après les travaux ; ce qui empire se voit.
            v = VilleFigee.Choisir("amenagement"); Choix(v, PagesDeLaVille.PLACE); var e = v.Devis.Endroit; int pires = 0; for (int k = 0; k < v.Plan.Vues.Count; k++) { var x = v.Plan.Vues[k]; int avant = v.Plan.Maisons[v.Devis.Lot].Classes[k]; var apres = e.Vues.Find(n => n.Vue == x.Vue); CollectionAssert.AreEqual(new[] { x.Nom, x.Mots[avant], apres.Mot }, Ligne(x.Nom)); var mot = DefautsDeLEcran.Textes(volet.Cadre).Last(t => t.transform.parent.name == x.Nom && t.text == apres.Mot); Assert.AreEqual(apres.Classe > avant, mot.color == Pieces.Couleur(Ton.Mauvais), x.Nom); if (apres.Classe > avant) pires++; } Assert.AreEqual(1, pires);
            v.Devis = null; Choix(v, PagesDeLaVille.PLACE); foreach (var x in v.Plan.Vues) Assert.AreEqual(2, Ligne(x.Nom).Length); v = VilleFigee.Choisir("puits"); Choix(v, PagesDeLaVille.PLACE); foreach (string dit in MotsDuPlan.DireLEndroit(v.Devis.Endroit).Split('\n')) Assert.IsTrue(Montre(dit), dit); CollectionAssert.AreEqual(new[] { "Son eau", MotsDuPlan.DeLEndroit(v.Devis.Endroit)[0].mot }, Ligne("Son eau"));
        }

        // On dit où l'on est comme on le dirait à un voisin, dans chacun des quartiers que sert le monde.
        [Test] public void Chaque_quartier_se_dit()
        {
            var s = VilleFigee.Etat().Site; var dits = new Dictionary<string, string> { ["Le Château"] = "au Château", ["Saint-Léger"] = "à Saint-Léger", ["Les Prêcheurs"] = "aux Prêcheurs", ["Les Tanneurs"] = "aux Tanneurs", ["La rue Basse"] = "rue Basse", ["Les Tisserands"] = "aux Tisserands", ["Le Levant"] = "au Levant", ["Le faubourg d'Italie"] = "faubourg d'Italie", ["Le faubourg Granier"] = "faubourg Granier", ["Le faubourg du Pont"] = "faubourg du Pont", ["Lémenc"] = "à Lémenc" };
            CollectionAssert.AreEquivalent(dits.Keys, s.Zones.Select(z => z.Nom)); foreach (var z in s.Zones) Assert.AreEqual(dits[z.Nom], MotsDesTravaux.Quartier(s, s.Lots.First(l => s.Zones[l.Zone] == z)));
        }

        // Le mot du bouton, ce qu'il faut chiffrer et l'ordre qui part suivent ce que le joueur a choisi et ce qui s'y tient.
        [Test] public void L_ordre_suit_ce_que_le_joueur_a_choisi()
        {
            EtatDeLaVille De(string cas) { var x = VilleFigee.Choisir(cas); x.Cite.Joueur = x.Cite.Maitre = JOUEUR; return x; }
            const long ICI = 10433; var v = De("accepte"); int libre = v.Devis.Lot; Assert.IsTrue(v.Libre(v.Site.Lots[libre])); Assert.AreEqual((MotsDesTravaux.BATIR, "maison " + libre + " Bâtir logis", ClientCite.Batir(JOUEUR, ICI, libre, "logis"), "logis"), (v.NomDeLOrdre, v.Sujet, v.Intention, v.UsageDuDevis)); v = De("puits"); Assert.AreEqual((MotsDesTravaux.CREUSER, ClientCite.Batir(JOUEUR, ICI, v.Devis.Lot, ClientCite.PUITS)), (v.NomDeLOrdre, v.Intention)); v = De("ruine"); Assert.AreEqual((MotsDesTravaux.RELEVER, MotsDesTravaux.BATIR, ClientCite.Batir(JOUEUR, ICI, v.Devis.Lot, "logis")), (v.NomDeLOrdre, v.Ordre, v.Intention));
            v = De("amenagement"); int bati = v.Devis.Lot; Assert.AreEqual((MotsDesTravaux.AMENAGER, ClientCite.Amenager(JOUEUR, ICI, bati, "four"), "four"), (v.NomDeLOrdre, v.Intention, v.UsageDuDevis)); v.Choisir(v.MaisonSur(bati).Usage); Assert.AreEqual((MotsDesTravaux.AMELIORER, ClientCite.Ameliorer(JOUEUR, ICI, bati), (string)null), (v.NomDeLOrdre, v.Intention, v.UsageDuDevis)); v = De("ouvrage"); Assert.AreEqual((MotsDesTravaux.AGRANDIR, "enceinte -1", ClientCite.Agrandir(JOUEUR, ICI, ClientCite.ENCEINTE)), (v.NomDeLOrdre, v.Sujet, v.Intention));
            v = De("reparation"); v.Cite.Chantiers.RemoveAll(x => x.Ouvrage == ClientCite.REPARATION); Assert.AreEqual((MotsDesTravaux.REPARER, "reparation -1", ClientCite.Reparer(JOUEUR, ICI)), (v.NomDeLOrdre, v.Sujet, v.Intention));
            // Un chantier ouvert, un ordre déposé, rien de choisi : rien à chiffrer.
            v = De("accepte"); v.Viser((ClientCite.MAISON, v.Cite.Chantiers[0].Lot)); Assert.IsNotNull(v.Chantier); Assert.IsNull(v.Sujet); v.Viser(v.Cite.Promis[0]); Assert.IsTrue(v.Promis); Assert.IsNull(v.Sujet); v.Viser(null); Assert.IsNull(v.Sujet); Assert.IsNull(new PagesDeLaVille(v, main).Choisie);
            // La maison change sous le choix du joueur : ce qu'il en ferait repart de ce qu'elle est devenue.
            v = De("accepte"); v.Choisir("forge"); Assert.IsFalse(v.Rejoindre()); var avant = v.MaisonSur; v.MaisonSur = lot => lot == libre ? v.Site.Lots[libre].Avec("tannerie", 1, 1) : avant(lot); Assert.IsTrue(v.Rejoindre()); Assert.AreEqual(("tannerie", MotsDesTravaux.AMELIORER), (v.Usage, v.NomDeLOrdre)); Assert.IsFalse(v.Rejoindre()); Assert.AreSame(new PagesDeLaVille(v, main).Maison.Nom, new PagesDeLaVille(v, main).Choisie.Nom);
        }

        // ---------- Sous la souris ----------

        // Ce que montre la souris se nomme sans clic : ce que c'est, ce qui s'y passe, et en rouge ce qui n'y va pas. Chaque mot vient du monde.
        [Test] public void Ce_que_montre_la_souris_se_nomme()
        {
            var v = VilleFigee.Etat(); var c = v.Cite; var s = v.Site; var m = v.Metiers; var p = new PagesDeLaVille(v, main);
            Bulle Lire(Dessous d, string vue = null) { var b = p.SousLaSouris(d, vue); Assert.IsNotNull(b); Assert.IsFalse(string.IsNullOrWhiteSpace(b.Titre)); Assert.IsNull(TexteDuMonde.Interdit(b.EnTexte, IDENTIFIANTS), b.EnTexte); foreach (string faute in new[] { "  ", "..", "_" }) StringAssert.DoesNotContain(faute, b.EnTexte); return b; }
            Bulle Maison(int lot, string vue = null) => Lire(new Dessous { Cible = (ClientCite.MAISON, lot) }, vue); string Valeur(Bulle b, string libelle) => b.Lignes.Single(l => l.libelle == libelle).valeur;

            // Un atelier ouvert, un four fermé, une boutique sans chalands, une maison où l'on est au lit.
            int forge = VilleFigee.Forge(v); var sienne = m.Ateliers.Find(a => a.Lot == forge); var dite = Maison(forge); StringAssert.EndsWith(", forge", dite.Titre); Assert.AreEqual(m.Logis.Find(l => l.Lot == forge).Foyers.ToString(), Valeur(dite, "Foyers")); Assert.AreEqual(sienne.Bras + " bras", Valeur(dite, "Au travail hier")); Assert.AreEqual(MotsDuLivre.Peser(sienne.FaitKg), Valeur(dite, "Outils")); Assert.IsNull(dite.Refus);
            var four = m.Ateliers.Find(a => a.Usage == "four" && !a.Ouvert && a.Lot >= 0); Assert.AreEqual("Pas d'ouvrage hier, faute de farine.", Maison(four.Lot).Refus); var enTravaux = c.Chantiers.Select(x => x.Lot).ToList(); var boutique = m.Boutiques.Find(b => !b.Ouverte && !enTravaux.Contains(b.Lot) && !m.Ateliers.Exists(a => a.Lot == b.Lot)); Assert.AreEqual("Fermée hier : trop peu de chalands.", Maison(boutique.Lot).Refus);
            var fievreux = m.Logis.Find(l => l.Malades > 0); Assert.AreEqual(fievreux.Malades.ToString(), Valeur(Maison(fievreux.Lot), "Au lit, de fièvre")); Assert.IsFalse(dite.Lignes.Any(l => l.libelle == "Au lit, de fièvre"));

            // Une place à bâtir, une ruine, un ordre donné, un chantier, le château et les murs.
            var libre = s.Lots.First(l => v.Libre(l) && v.RuineSur(l.Rang) == null); dite = Maison(libre.Rang); Assert.AreEqual("Parcelle libre", dite.Titre); Assert.AreEqual(MotsDuLivre.Compter(libre.Foyers, "foyer", "foyers"), Valeur(dite, "Place pour")); dite = Maison(c.Ruines[0].Lot); Assert.AreEqual(("Maison brûlée", "Brûlée il y a " + c.Ruines[0].IlYAJours + " jours."), (dite.Titre, dite.Texte)); Assert.AreEqual("au jour suivant", Valeur(Maison(c.Promis[0].lot), "Le chantier s'ouvre"));
            var chantier = c.Chantiers.Find(x => x.Ouvrage == ClientCite.MAISON && !x.Amenagement); dite = Maison(chantier.Lot); Assert.AreEqual((MotsDesTravaux.Nommer(chantier, c, s), "Charpente."), (dite.Titre, dite.Texte)); Assert.AreEqual(MotsDuLivre.Centieme(chantier.Part), Valeur(dite, "Avancement")); Assert.AreEqual(TexteDuMonde.Jours(chantier.JoursRestants), Valeur(dite, "Reste")); chantier.Arret = "sans_grain"; Assert.AreEqual(MotsDesTravaux.Arret("sans_grain"), Maison(chantier.Lot).Refus); Assert.AreEqual("On en refait le dedans.", Maison(c.Chantiers.Find(x => x.Amenagement).Lot).Texte);
            dite = Lire(new Dessous { Cible = (ClientCite.FORTERESSE, -1) }); Assert.AreEqual((s.NomDeLaForteresse, s.EtapesDeLaForteresse[0] + "."), (dite.Titre, dite.Texte)); Assert.IsNotNull(Valeur(dite, "Avancement")); dite = Lire(new Dessous { Cible = (ClientCite.ENCEINTE, -1) }); Assert.AreEqual(s.Enceintes[0].Nom, dite.Titre); Assert.IsEmpty(dite.Lignes);

            // Un passant dit son métier et ce qu'il fait ; un bâtiment de tous, son nom, et l'ouvrage de son atelier s'il en a un.
            dite = Lire(new Dessous { Passant = VilleFigee.Passant(v) }); Assert.AreEqual(("Forgeron", "Porte des outils à la halle"), (dite.Titre, dite.Texte)); dite = Lire(new Dessous { Commun = "Moulin de la Leysse" }); Assert.AreEqual("Moulin de la Leysse", dite.Titre); Assert.AreEqual(m.Ateliers.Find(a => a.Commun == dite.Titre).Bras + " bras", Valeur(dite, "Au travail hier")); dite = Lire(new Dessous { Commun = "Saint-Léger" }); Assert.AreEqual("Saint-Léger", dite.EnTexte);

            // Le plan ouvert, le mot de cette vue pour cette maison, et sa mesure.
            foreach (var x in v.Plan.Vues) { int k = v.Plan.Vues.IndexOf(x); dite = Maison(forge, x.Vue); Assert.AreEqual("Forge", dite.Titre); Assert.AreEqual(x.Mots[v.Plan.Maisons[forge].Classes[k]], Valeur(dite, x.Nom)); Assert.AreEqual(MotsDuLivre.Phrase(MotsDuPlan.Mesurer(x.Vue, v.Plan.Maisons[forge].Mesures[k], v.Plan.Ans)), dite.Texte); }

            // Rien sous la souris, un passant perdu de vue, une ville que le monde n'a pas encore servie : rien à dire.
            Assert.IsTrue(default(Dessous).Rien); Assert.IsNull(p.SousLaSouris(default)); Assert.IsNull(p.SousLaSouris(new Dessous { Passant = -5 })); Assert.IsNull(new PagesDeLaVille(new EtatDeLaVille(), main).SousLaSouris(new Dessous { Cible = (ClientCite.MAISON, forge) }));
        }

        // Un point d'eau tient sur une ligne : elle y mène, et le petit bouton de ce qui le salit d'abord mène chez ceux-là.
        [Test] public void Une_eau_sale_mene_a_ce_qui_la_salit()
        {
            var v = VilleFigee.Etat(); var eaux = v.Livre.Plan.Eaux; Page(v, PagesDeLaVille.PLAN, "L'eau"); foreach (var e in eaux) Assert.AreEqual("suivre eau:" + e.Nom + " " + e.Lieux.Count, Cliquer(e.Nom));
            var pire = eaux[0]; var sale = pire.Souillent[0]; var boutons = volet.Cadre.GetComponentsInChildren<Button>(false).Where(b => b.name == sale.Nom && b.transform.parent.name == pire.Nom).ToArray(); Assert.AreEqual(1, boutons.Length); gestes.Clear(); boutons[0].onClick.Invoke(); Assert.AreEqual("suivre rejet:" + pire.Nom + " " + sale.Lieux.Count, gestes.Single()); StringAssert.Contains("Première à la salir : " + Mathf.RoundToInt((float)sale.Part * 100) + "\u00A0% de ses souillures, " + sale.Lieux.Count + " maisons.", boutons[0].GetComponent<Infobulle>().Phrase);
            var claire = eaux.Last(); Assert.IsFalse(volet.Cadre.GetComponentsInChildren<Button>(false).Any(b => b.transform.parent.name == claire.Nom && b.name != claire.Nom), "une eau claire n'accuse personne");
        }

        // ---------- Les signes, la barre, les lectures ----------

        // Chaque code que le monde sert a son icône à lui, et elle existe.
        [Test] public void Chaque_code_du_monde_a_son_icone()
        {
            var v = VilleFigee.Etat(); var l = v.Livre; void Propre(IEnumerable<string> codes, Func<string, string> signe, params string[] famille) { var tous = codes.Distinct().ToList(); Assert.IsNotEmpty(tous); foreach (string code in tous) { string icone = signe(code); Assert.IsNotNull(SocleInterface.Planche(icone), code); if (!famille.Contains(code)) Assert.AreNotEqual(signe("inconnu"), icone, "« " + code + " » a l'icône de sa famille"); } }
            Propre(v.Cite.Usages.Keys, SignesDeLaVille.Usage, "logis"); Propre(l.Biens.Select(b => b.Bien).Concat(l.Matieres.Select(m => m.Matiere)).Concat(v.Metiers.Biens.Select(b => b.Bien)), SignesDeLaVille.Matiere); Propre(l.Panier.Postes.Concat(l.Grenier.Postes).Select(p => p.Poste), SignesDeLaVille.Mouvement, "recolte"); Propre(v.Plan.Vues.Select(x => x.Vue), SignesDeLaVille.Vue); Propre(l.Bras.Where(b => b.Usage == null).Select(b => b.Metier), m => SignesDeLaVille.Metier(m, null)); CollectionAssert.AllItemsAreUnique(v.Cite.Usages.Keys.Select(SignesDeLaVille.Usage)); CollectionAssert.AreEquivalent(v.Plan.Vues.Select(x => x.Vue), PagesDeLaVille.VUES.Select(x => x.vue));
            // Un chantier a la même icône dans les listes du pays et dans la ville.
            foreach (var (ouvrage, lot) in v.Cite.Usages.Keys.Select(u => (u, (long?)1)).Concat(new[] { (ClientCite.FORTERESSE, (long?)null), (ClientCite.ENCEINTE, null) })) Assert.AreEqual(SignesDeLaVille.Ouvrage(lot == null ? ouvrage : ClientCite.MAISON, lot == null ? null : ouvrage), PagesDuPays.IconeDeChantier(new ChantierDuRegistre { Ouvrage = ouvrage, Lot = lot }), ouvrage);
        }

        [Test] public void La_barre_dit_ou_l_on_est_et_ce_qui_est_ouvert()
        {
            var barre = new BarreDeLaCite(toile, () => gestes.Add("ville"), () => gestes.Add("carte"), () => gestes.Add("bâtir"), () => gestes.Add("plan"), () => gestes.Add("marcher")); Button B(string nom) => barre.Cadre.GetComponentsInChildren<Button>(false).SingleOrDefault(b => b.name == nom); Assert.IsNull(B(BarreDeLaCite.ICI), "aucune ville encore"); float sans = barre.Cadre.sizeDelta.x;
            barre.Afficher("Chambéry", true, false, false); Assert.Greater(barre.Cadre.sizeDelta.x, sans); CollectionAssert.IsEmpty(DefautsDeLEcran.Tous(barre.Cadre, IDENTIFIANTS)); CollectionAssert.IsEmpty(DefautsDeLEcran.Recouvrements(barre.Cadre.GetComponentsInChildren<Button>(false).Select(b => (RectTransform)b.transform).ToArray())); CollectionAssert.IsEmpty(DefautsDeLEcran.HorsDeLEcran(barre.Cadre)); Assert.IsTrue(DefautsDeLEcran.Textes(barre.Cadre).Any(t => t.text == "Chambéry"));
            foreach (string nom in new[] { BarreDeLaCite.ICI, BarreDeLaCite.CARTE, BarreDeLaCite.BATIR, BarreDeLaCite.PLAN, BarreDeLaCite.MARCHER }) B(nom).onClick.Invoke(); CollectionAssert.AreEqual(new[] { "ville", "carte", "bâtir", "plan", "marcher" }, gestes);
        }

        // Une lecture à la fois ; ce qu'on a lu reste montré pendant qu'on relit le même sujet, et s'efface dès qu'on en change ; un échec garde ce qu'on savait, le dit, et se rejoue plus tard.
        [Test] public void Une_lecture_suit_son_sujet_et_son_jour()
        {
            var r = new Relecture<string>("le devis"); int lues = 0; Lecture<string> suivante = Lecture<string>.De("a"); Lecture<string> Lire() { lues++; return suivante; } float t = 0; bool Lue(string sujet, long jour) { t += 1; bool change = r.Pas(sujet, jour, t, Lire); if (r.EnVol) { PartieFigee.Attendre(() => (change |= r.Pas(sujet, jour, t, Lire)) || !r.EnVol); } return change; }
            Assert.IsFalse(r.Pas(null, 1, 0, Lire)); Assert.IsFalse(r.EnVol); Assert.IsTrue(Lue("x", 1)); Assert.AreEqual(("a", "x", 1L, (string)null), (r.Donnees, r.Sujet, r.Jour, r.Absence)); Assert.IsTrue(r.AJour(1)); Assert.IsFalse(r.AJour(2)); Lue("x", 1); Assert.AreEqual(1, lues, "rien n'a changé : rien à relire"); suivante = Lecture<string>.De("b"); Lue("x", 2); Assert.AreEqual(("b", 2, 2L), (r.Donnees, lues, r.Jour));
            r.Perimer(); Assert.IsFalse(r.AJour(2)); suivante = Lecture<string>.Absent("panne"); Lue("x", 2); Assert.AreEqual(("b", "panne"), (r.Donnees, r.Absence), "ce qu'on savait reste"); Assert.IsFalse(r.AJour(2)); int avant = lues; r.Pas("x", 2, t + 1, Lire); Assert.IsFalse(r.EnVol, "un échec ne se rejoue pas aussitôt"); t += 2; suivante = Lecture<string>.De("c"); Lue("x", 2); Assert.AreEqual(("c", (string)null, avant + 1), (r.Donnees, r.Absence, lues)); r.Pas("y", 2, t, Lire); Assert.IsNull(r.Donnees, "un autre sujet : ce qu'on savait ne vaut plus"); PartieFigee.Attendre(() => { r.Pas("y", 2, t += 1, Lire); return !r.EnVol && r.Donnees != null; }); Assert.IsTrue(Lue(null, 2)); Assert.IsNull(r.Donnees);
        }
    }
}
