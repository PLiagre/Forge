using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    // Comment ce que le monde écrit prend sa place à l'écran : ses colonnes, ses tons, et l'écran où mène chaque clic.
    public sealed class DessinServiTests
    {
        GameObject objet; Feuille feuille; EtatDuPays etat; MainDuJoueur main; DessinServi dessin; readonly List<string> menes = new List<string>();

        [SetUp] public void Ouvrir()
        {
            objet = new GameObject("Toile de contrôle", typeof(RectTransform), typeof(Canvas)); feuille = new Feuille(SocleInterface.Cadre(objet.transform, "Page", 0, 0, 400, 0), 400); etat = PartieFigee.Etat(); menes.Clear();
            main = new MainDuJoueur { Ouvrir = (page, onglet) => menes.Add(page + " / " + onglet), Regarder = (page, m) => menes.Add(page + " " + m), Garder = c => menes.Add("terre " + c), Paix = m => menes.Add("paix " + m), Decider = d => menes.Add("décision " + d) }; dessin = new DessinServi(etat, main);
        }
        [TearDown] public void Fermer() => UnityEngine.Object.DestroyImmediate(objet);

        static BulleServie Bulle(string titre) => new BulleServie { Titre = titre };
        static RangeeServie Rangee(string nom, params string[] cases) => new RangeeServie { Cle = nom, Icone = "Cabinet/ecu", Nom = nom, Bulle = Bulle(nom), Cases = cases.Select(c => new CaseServie { Texte = c }).ToList() };
        static GesteServi Geste(string nom) => new GesteServi { Nom = nom, Icone = "Cabinet/croix", Intention = "{}", Bulle = Bulle(nom) };
        void Dessiner(bool reglage, params RangeeServie[] rangees) { feuille.Commencer(); dessin.Rangees(feuille, rangees, reglage); feuille.Finir(); }
        // Les textes et les boutons montrés d'une rangée, de gauche à droite, sans son nom : où chacun commence et finit.
        (string dit, float debut, float fin)[] Places(string rangee)
        {
            var cadre = objet.GetComponentsInChildren<Button>(false).Single(b => b.name == rangee && b.transform.parent == feuille.Cadre).transform; return cadre.Cast<RectTransform>().Where(t => t.gameObject.activeSelf && (t.GetComponent<Button>() != null || t.TryGetComponent<Text>(out var x) && x.text.Length > 0)).OrderBy(t => t.anchoredPosition.x)
                .Select(t => (t.TryGetComponent<Text>(out var x) ? x.text : t.name, t.anchoredPosition.x, t.anchoredPosition.x + t.sizeDelta.x)).Skip(1).ToArray();
        }

        // D'une rangée à l'autre, les valeurs se rangent en colonnes comptées depuis la droite ; un bouton que l'une n'a pas garde sa place.
        [Test] public void Les_valeurs_se_rangent_en_colonnes()
        {
            var une = Rangee("Une", "1", "12 000 hommes"); une.Gestes.Add(Geste("Appeler")); Dessiner(false, une, Rangee("Deux", "ne peut pas venir", "3"), Rangee("Trois", "7")); var a = Places("Une"); var b = Places("Deux"); var c = Places("Trois"); Assert.That((a.Length, b.Length, c.Length), Is.EqualTo((3, 2, 1))); Assert.That(a[2].dit, Is.EqualTo("Appeler"));
            Assert.That(b[1].fin, Is.EqualTo(a[1].fin).Within(.01f)); Assert.That(c[0].fin, Is.EqualTo(a[1].fin).Within(.01f)); Assert.That(b[0].fin, Is.EqualTo(a[0].fin).Within(.01f)); Assert.That(a[1].fin, Is.LessThan(a[2].debut), "la valeur passe sous le bouton"); Assert.That(a[0].fin, Is.LessThan(a[1].debut), "deux colonnes se touchent"); Assert.That(a[2].fin, Is.LessThanOrEqualTo(feuille.Largeur));
            // Sans bouton nulle part, les valeurs vont jusqu'au bord.
            Dessiner(false, Rangee("Seule", "3")); Assert.That(Places("Seule")[0].fin, Is.GreaterThan(a[1].fin));
        }
        // Une rangée qui a beaucoup à dire n'ôte pas leur place aux noms des autres ; ses icônes, elles, gardent leur colonne.
        [Test] public void Un_long_texte_ne_coupe_pas_le_nom_des_autres()
        {
            var longue = Rangee("Dans sa maison", "Premier dans la succession · Frère"); Dessiner(false, Rangee("Administration", "7"), longue, Rangee("Ce qu'il sait faire à la guerre", "contre 16 ans", "17 ans")); Assert.That(DefautsDeLEcran.Coupes(feuille.Cadre), Is.Empty);
            var a = Places("Administration"); Assert.That(a[0].fin, Is.EqualTo(Places("Dans sa maison")[0].fin).Within(.01f), "les valeurs ne s'alignent plus à droite"); RangeeServie Effets(string nom, params string[] cases) { var r = Rangee(nom, cases); foreach (var c in r.Cases) c.Icone = "Cabinet/ecu"; return r; }
            Dessiner(false, Effets("Une", "+5 %", "+10 %"), Effets("Deux", "+125 %", "−5")); Assert.That((Places("Une")[0].debut, Places("Une")[0].fin), Is.EqualTo((Places("Deux")[0].debut, Places("Deux")[0].fin)), "les effets ne se rangent plus en colonnes");
            // Trop long pour la rangée, il se coupe ; le nom, jamais tant qu'il tient dans les deux tiers de la place.
            Dessiner(false, Rangee("Amédée VIII de Savoie-Achaïe", "lettré, éloquent, vaillant, robuste, fécond, loyal, né hors mariage", "34 ans"), Rangee("Un seigneur dont le nom prend à lui seul toute la rangée", "lettré, éloquent, vaillant, robuste, fécond, loyal", "34 ans"));
            string Dit(string nom) => DefautsDeLEcran.Textes(objet.GetComponentsInChildren<Button>(false).Single(b => b.name == nom).transform).OrderBy(t => t.rectTransform.anchoredPosition.x).First().text; Assert.That(Dit("Amédée VIII de Savoie-Achaïe"), Is.EqualTo("Amédée VIII de Savoie-Achaïe"), "le texte mange le nom");
            var b2 = Places("Amédée VIII de Savoie-Achaïe"); Assert.That(b2[0].dit, Does.StartWith("lettré, élo").And.EndsWith("…")); Assert.That(b2[1].dit, Is.EqualTo("34 ans")); Assert.That(Dit("Un seigneur dont le nom prend à lui seul toute la rangée"), Does.StartWith("Un seigneur").And.EndsWith("…")); Assert.That(DefautsDeLEcran.Debordent(feuille.Cadre), Is.Empty);
        }
        // Un geste qui a un libellé l'écrit en entier dans son bouton, et les boutons de même rang se rangent en colonnes, du plus large.
        [Test] public void Un_bouton_ecrit_son_libelle_et_les_boutons_se_rangent_en_colonnes()
        {
            GesteServi Somme(string nom, string libelle) { var g = Geste(nom); g.Libelle = libelle; return g; }
            var une = Rangee("Une", "10 jours"); une.Gestes.Add(Somme("Prêter peu", "4 200")); une.Gestes.Add(Somme("Prêter tout", "118 000")); var deux = Rangee("Deux", "14 jours"); deux.Gestes.Add(Somme("Prêter", "950")); var trois = Rangee("Trois", "3 jours"); trois.Gestes.Add(Geste("Fermer"));
            Dessiner(false, une, deux, trois); var a = Places("Une"); var b = Places("Deux"); var c = Places("Trois"); Assert.That((a.Length, b.Length, c.Length), Is.EqualTo((3, 2, 2)));
            Assert.That((b[1].debut, b[1].fin), Is.EqualTo((a[2].debut, a[2].fin))); Assert.That((c[1].debut, c[1].fin), Is.EqualTo((a[2].debut, a[2].fin))); Assert.That(a[1].fin, Is.LessThan(a[2].debut), "deux boutons se touchent"); Assert.That(a[0].fin, Is.LessThan(a[1].debut), "la valeur passe sous le bouton"); Assert.That(b[0].fin, Is.EqualTo(a[0].fin).Within(.01f));
            var libelles = objet.GetComponentsInChildren<Text>(false).Where(t => t.name == "Libellé").Select(t => t.text).ToArray(); Assert.That(libelles, Is.EquivalentTo(new[] { "4 200", "118 000", "950" }), "un libellé est coupé ou manque");
        }
        // Dans un réglage, une coche dit ce qui vaut, et sa place reste vide ailleurs.
        [Test] public void Un_reglage_coche_ce_qui_vaut()
        {
            var tenue = Rangee("Tenue", "−807"); tenue.Choisie = true; Dessiner(true, Rangee("Modeste", "−485"), tenue); Assert.That(Places("Tenue")[0].fin, Is.EqualTo(Places("Modeste")[0].fin).Within(.01f)); var coche = SocleInterface.Planche("AlertesEtOrdres/coche"); bool Cochee(string nom) => objet.GetComponentsInChildren<RawImage>(false).Any(i => i.texture == coche && i.transform.parent.name == nom);
            Assert.That((Cochee("Tenue"), Cochee("Modeste")), Is.EqualTo((true, false)));
        }
        // Un arbre de cinq : une accomplie et une ouverte en haut ; dessous, une qui les attend toutes les deux, une à prendre, et une qui n'attend que l'ouverte.
        RangeeServie Mission(string cle, int colonne, int ligne, params string[] apres) { var r = Rangee(cle); r.Place = new PlaceServie { Colonne = colonne, Ligne = ligne, Apres = apres.ToList() }; return r; }
        PageServie UnArbre()
        {
            GesteServi Prendre(string nom, string refus) { var g = Geste("Prendre " + nom); g.Refus = refus; return g; } var faite = Mission("Faite", 0, 0); faite.Choisie = true; var ouverte = Mission("Ouverte", 2, 0); ouverte.Part = .4; ouverte.Vers = new Destination { Ou = Destination.TERRE, Quoi = "10433" };
            var fermee = Mission("Fermée", 1, 1, "Faite", "Ouverte"); fermee.Agir = Prendre("Fermée", "il faut d'abord « Ouverte »"); var prete = Mission("Prête", 0, 1, "Faite"); prete.Agir = Prendre("Prête", null); prete.Cases.Add(new CaseServie { Texte = "à prendre", Ton = TonServi.Bon }); var loin = Mission("Loin", 2, 1, "Ouverte"); loin.Agir = Prendre("Loin", "il faut d'abord « Ouverte »");
            return new PageServie { Sections = { new SectionServie { Titre = "L'arbre", Forme = FormeServie.Arbre, Rangees = { faite, ouverte, fermee, prete, loin } } } };
        }
        void Dessiner(PageServie page) { feuille.Commencer(); dessin.Ecrire(feuille, page); feuille.Finir(); }
        Button Noeud(string nom) => objet.GetComponentsInChildren<Button>(false).Single(b => b.name == nom); Rect Place(string nom) { var t = (RectTransform)Noeud(nom).transform; return new Rect(t.anchoredPosition.x, -t.anchoredPosition.y, t.sizeDelta.x, t.sizeDelta.y); }
        // La couleur du trait qui passe là, le dernier posé sur les autres ; nulle où il n'en passe pas.
        Color? Trait(float x, float y) { Color? ici = null; foreach (var t in objet.GetComponentsInChildren<Image>(false).Where(i => i.name == "Trait")) { var r = t.rectTransform; if (x >= r.anchoredPosition.x - .01f && x <= r.anchoredPosition.x + r.sizeDelta.x + .01f && y >= -r.anchoredPosition.y - .01f && y <= -r.anchoredPosition.y + r.sizeDelta.y + .01f) ici = t.color; } return ici; }

        // Chaque rangée a sa place, sans en toucher une autre ; un clic prend ce qui est à prendre, mène là où une mission ouverte se joue, et celle qui attend dit pourquoi.
        [Test] public void Un_arbre_pose_chaque_rangee_a_sa_place_et_son_clic_au_monde()
        {
            string parti = null; main.Depot = new Depot(json => { parti = json; return RecuIntention.Absente("contrôle"); }, () => "grande-12"); Dessiner(UnArbre()); string[] noms = { "Faite", "Ouverte", "Prendre Fermée", "Prendre Prête", "Prendre Loin" }; var places = noms.Select(Place).ToArray();
            for (int i = 0; i < places.Length; i++) { Assert.That(places[i].xMin >= -.01f && places[i].xMax <= feuille.Largeur + .01f, Is.True, noms[i] + " sort de la page"); for (int j = i + 1; j < places.Length; j++) Assert.That(places[i].Overlaps(places[j]), Is.False, noms[i] + " touche " + noms[j]); }
            Assert.That((places[0].y, places[2].y, places[2].y), Is.EqualTo((places[1].y, places[3].y, places[4].y))); Assert.That(places[2].yMin, Is.GreaterThan(places[0].yMax)); Assert.That((places[0].x, places[1].x), Is.EqualTo((places[3].x, places[4].x)), "une colonne n'est pas droite");
            Assert.That(Noeud("Prendre Fermée").interactable || Noeud("Prendre Loin").interactable, Is.False); Assert.That(Noeud("Prendre Fermée").GetComponent<Infobulle>().Phrase, Does.Contain("Il faut d'abord « Ouverte »")); Noeud("Ouverte").onClick.Invoke(); Assert.That(menes, Is.EqualTo(new[] { "terre 10433" })); Noeud("Prendre Prête").onClick.Invoke(); for (int k = 0; k < 200 && parti == null; k++) System.Threading.Thread.Sleep(10); Assert.That(parti, Is.EqualTo("{}"));
            // La coche est à l'accomplie, le cerne à celle qui est à prendre, la jauge à l'ouverte.
            string[] Portent(string piece) => noms.Where(n => Noeud(n).GetComponentsInChildren<Transform>(false).Any(t => t.name == piece)).ToArray(); Assert.That(Portent("Accomplie"), Is.EqualTo(new[] { "Faite" })); Assert.That(Portent("À prendre"), Is.EqualTo(new[] { "Prendre Prête" })); Assert.That(Noeud("Prendre Prête").GetComponentsInChildren<Text>(false).Select(t => t.text), Does.Contain("à prendre"));
        }

        // Un trait descend de chaque rangée vers celles qui la suivent. Doré sous une accomplie, il n'entre doré chez la suivante que si rien d'autre ne lui manque.
        [Test] public void Les_traits_d_un_arbre_se_dorent_sous_ce_qui_est_accompli()
        {
            Dessiner(UnArbre()); Color or = SocleInterface.Couleur("or-clair"), metal = SocleInterface.Couleur("metal"); float Milieu(string nom) => Place(nom).center.x; const float PRES = 3; float pied = Place("Faite").yMax + PRES, tete = Place("Prendre Fermée").yMin - PRES;
            Assert.That((Trait(Milieu("Faite"), pied), Trait(Milieu("Ouverte"), pied)), Is.EqualTo(((Color?)or, (Color?)metal))); Assert.That((Trait(Milieu("Prendre Prête"), tete), Trait(Milieu("Prendre Fermée"), tete), Trait(Milieu("Prendre Loin"), tete)), Is.EqualTo(((Color?)or, (Color?)metal, (Color?)metal)));
            Assert.That(Trait((Milieu("Faite") + Milieu("Prendre Fermée")) / 2, (pied + tete) / 2), Is.EqualTo((Color?)or), "de l'accomplie vers celle du milieu"); Assert.That(Trait((Milieu("Ouverte") + Milieu("Prendre Fermée")) / 2, (pied + tete) / 2), Is.EqualTo((Color?)metal), "de l'ouverte vers celle du milieu"); Assert.That(Trait(Milieu("Prendre Fermée"), pied), Is.Null, "un trait sort de rien");
            // Une page plus courte ne garde ni rangée ni trait de la précédente.
            var courte = UnArbre(); courte.Sections[0].Rangees.RemoveRange(1, 4); Dessiner(courte); Assert.That(objet.GetComponentsInChildren<Image>(false).Count(i => i.name == "Trait"), Is.Zero); Assert.That(objet.GetComponentsInChildren<Button>(false).Length, Is.EqualTo(1));
        }

        [Test] public void Chaque_ton_et_chaque_destination_ont_leur_ecran()
        {
            var tons = ((TonServi[])Enum.GetValues(typeof(TonServi))).Select(DessinServi.De).ToArray(); Assert.That(tons.Distinct().Count(), Is.EqualTo(tons.Length), "deux tons du monde se ressemblent"); void Mener(string ou, string quoi, string sujet = null) => dessin.Mener(new Destination { Ou = ou, Quoi = quoi, Sujet = sujet });
            string[] servies = { PageServie.TRESOR, PageServie.COMMERCE, PageServie.DETTES, PageServie.AFFAIRES, PageServie.PAYS_DU_MONDE, PageServie.INTRIGUE, PageServie.EMPIRE, PageServie.EGLISE, PageServie.MISSIONS, PageServie.VASSAUX, PageServie.FAMILLE, PageServie.CONSEIL, PageServie.ORDRES, PageServie.LOIS }; foreach (string page in servies) Mener(Destination.PAGE, page); Mener(Destination.PAGE, PageServie.PAYS, "grande-10"); Mener(Destination.PAGE, PageServie.VASSAL, "vassal-1"); Mener(Destination.PAGE, PageServie.PERSONNE, "personne-1"); Mener(Destination.PAGE, PageServie.INTRIGUER, "grande-10"); Mener(Destination.TERRE, "10433"); Mener(Destination.PAIX, "grande-3"); Mener(Destination.DECISION, "offre:0"); Mener(Destination.VOLET, Destination.ARMEES); Mener(Destination.VOLET, Destination.DIPLOMATIE); Mener(Destination.VOLET, Destination.GOUVERNEMENT);
            Assert.That(menes, Is.EqualTo(new[] { "Économie / Trésor", "Économie / Commerce", "Économie / Dettes", "Diplomatie / Vos affaires", "Diplomatie / Les pays", "Diplomatie / Vos intrigues", "Diplomatie / L'Empire", "Diplomatie / L'Église", "Missions / Missions", "Terres / Vos vassaux", "Pays / Famille", "Pays / Conseil", "Pays / Ordres", "Pays / Lois", "pays grande-10", "vassal vassal-1", "personne personne-1", "intriguer grande-10", "terre 10433", "paix grande-3", "décision offre:0", "Armées / ", "Diplomatie / ", "Pays / " })); Assert.Throws<ArgumentException>(() => Mener(Destination.PAGE, PageServie.BANDEAU), "le bandeau n'a pas de place au volet");
            // Chaque onglet où le monde mène existe au volet.
            var pages = new PagesDuPays(etat, main).Pages; foreach (string page in servies) { var (ou, onglet) = PagesDuPays.OuSeMontre(page); Assert.That(pages.Single(p => p.Nom == ou).Onglets.Select(o => o.Nom), Does.Contain(onglet)); }
        }
    }
}
