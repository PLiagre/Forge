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
            main = new MainDuJoueur { Ouvrir = (page, onglet) => menes.Add(page + " / " + onglet), Pays = m => menes.Add("pays " + m), Garder = c => menes.Add("terre " + c), Paix = m => menes.Add("paix " + m), Decider = d => menes.Add("décision " + d) }; dessin = new DessinServi(etat, main);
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
        [Test] public void Chaque_ton_et_chaque_destination_ont_leur_ecran()
        {
            var tons = ((TonServi[])Enum.GetValues(typeof(TonServi))).Select(DessinServi.De).ToArray(); Assert.That(tons.Distinct().Count(), Is.EqualTo(tons.Length), "deux tons du monde se ressemblent"); void Mener(string ou, string quoi, string sujet = null) => dessin.Mener(new Destination { Ou = ou, Quoi = quoi, Sujet = sujet });
            string[] servies = { PageServie.TRESOR, PageServie.COMMERCE, PageServie.DETTES, PageServie.AFFAIRES, PageServie.PAYS_DU_MONDE }; foreach (string page in servies) Mener(Destination.PAGE, page); Mener(Destination.PAGE, PageServie.PAYS, "grande-10"); Mener(Destination.TERRE, "10433"); Mener(Destination.PAIX, "grande-3"); Mener(Destination.DECISION, "offre:0"); Mener(Destination.VOLET, Destination.ARMEES); Mener(Destination.VOLET, Destination.DIPLOMATIE);
            Assert.That(menes, Is.EqualTo(new[] { "Économie / Trésor", "Économie / Commerce", "Économie / Dettes", "Diplomatie / Vos affaires", "Diplomatie / Les pays", "pays grande-10", "terre 10433", "paix grande-3", "décision offre:0", "Armées / ", "Diplomatie / " })); Assert.Throws<ArgumentException>(() => Mener(Destination.PAGE, PageServie.BANDEAU), "le bandeau n'a pas de place au volet");
            // Chaque onglet où le monde mène existe au volet.
            var pages = new PagesDuPays(etat, main).Pages; foreach (string page in servies) { var (ou, onglet) = PagesDuPays.OuSeMontre(page); Assert.That(pages.Single(p => p.Nom == ou).Onglets.Select(o => o.Nom), Does.Contain(onglet)); }
        }
    }
}
