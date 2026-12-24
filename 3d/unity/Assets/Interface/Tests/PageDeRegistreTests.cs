using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    // La page de registre : ses lignes se suivent sans se couvrir, mènent où elles disent, laissent passer la molette et gardent leur
    // place d'une écriture à l'autre. La commande enfoncée et le bandeau, que les mêmes écrans emploient, se jugent ici aussi.
    public sealed class PageDeRegistreTests
    {
        const float LARGEUR = 712, HAUTEUR = 300; static readonly float[] COLONNES = { 116, 130 };
        GameObject toile; PageDeRegistre page; List<string> suivies;

        [SetUp] public void Ouvrir() { toile = new GameObject("Toile", typeof(Canvas), typeof(GraphicRaycaster)); suivies = new List<string>(); page = PageDeRegistre.Poser(toile.transform, "Page", 24, 88, LARGEUR, HAUTEUR, COLONNES, suivies.Add); }
        [TearDown] public void Fermer() => UnityEngine.Object.DestroyImmediate(toile);

        static LigneDeRegistre Ligne(string cle, string libelle, string note = null, string faute = null, bool mene = true, params string[] mesures) => new LigneDeRegistre { Cle = cle, Libelle = libelle, Note = note, Faute = faute, Phrase = mene ? "Mène sur place." : null, Mesures = mesures };
        static LigneDeRegistre[] Trois => new[] { new LigneDeRegistre { Libelle = "Ce que la ville fait", Rubrique = true }, Ligne("pain", "Pain", "Se mange dans la journée.", "Il en manque.", true, "12 kg", "3 jours"), Ligne("drap", "Drap", mene: false, mesures: "4 kg") };
        RectTransform Contenu => (RectTransform)page.transform.Find("Contenu");
        RectTransform[] Rangs => Contenu.Cast<Transform>().Where(t => t.gameObject.activeSelf).Cast<RectTransform>().ToArray();
        static float Haut(RectTransform r) => -r.anchoredPosition.y;
        static Text Ecrit(RectTransform rang, string mot) => rang.GetComponentsInChildren<Text>().Single(t => t.text == mot);

        [Test] public void LesLignesSeSuiventSansSeCouvrir()
        {
            page.Ecrire(Trois); var rangs = Rangs; Assert.AreEqual(3, rangs.Length); float y = 0; foreach (var r in rangs) { Assert.AreEqual(y, Haut(r), 0.01f); Assert.Greater(r.rect.height, 20); y += r.rect.height; } Assert.AreEqual(y, Contenu.rect.height, 0.01f);
            // Dans une ligne : le libellé et ses mesures côte à côte, la note dessous, puis la faute, chacun à sa place.
            var pain = rangs[1]; var ecrits = pain.GetComponentsInChildren<Text>().ToDictionary(t => t.text, t => t.rectTransform); float Bas(string mot) => Haut(ecrits[mot]) + ecrits[mot].rect.height;
            Assert.AreEqual(Haut(ecrits["Pain"]), Haut(ecrits["12 kg"]), 0.01f); Assert.GreaterOrEqual(Haut(ecrits["Se mange dans la journée."]), Bas("Pain") - 0.01f); Assert.GreaterOrEqual(Haut(ecrits["Il en manque."]), Bas("Se mange dans la journée.") - 0.01f); Assert.LessOrEqual(Bas("Il en manque."), pain.rect.height);
            float x = ecrits["Pain"].anchoredPosition.x + ecrits["Pain"].rect.width; Assert.AreEqual(x, ecrits["12 kg"].anchoredPosition.x, 0.01f); Assert.AreEqual(x + COLONNES[0], ecrits["3 jours"].anchoredPosition.x, 0.01f); Assert.IsTrue(new[] { "12 kg", "3 jours" }.All(m => Ecrit(pain, m).alignment == TextAnchor.UpperRight));
            Assert.LessOrEqual(ecrits["3 jours"].anchoredPosition.x + COLONNES[1], pain.rect.width); Assert.Less(rangs[2].rect.height, pain.rect.height, "une ligne sans note ni faute n'en garde pas la place");
        }

        [Test] public void UneLigneMeneOuElleDitEtSeMarque()
        {
            page.Ecrire(Trois); var pain = Rangs[1].GetComponent<Button>(); var drap = Rangs[2].GetComponent<Button>(); GameObject Marque(int k) => Rangs[k].Find("Marque").gameObject;
            Assert.IsTrue(pain.interactable); Assert.IsFalse(drap.interactable); Assert.IsFalse(Rangs[0].GetComponent<Button>().interactable); Assert.AreEqual("Mène sur place.", pain.GetComponent<Infobulle>().Phrase); Assert.IsFalse(drap.GetComponent<Infobulle>().enabled); Assert.IsFalse(Marque(1).activeSelf);
            pain.onClick.Invoke(); pain.onClick.Invoke(); CollectionAssert.AreEqual(new[] { "pain", "pain" }, suivies, "chaque clic compte"); Assert.AreEqual("pain", page.Suivie); Assert.IsTrue(Marque(1).activeSelf); Assert.IsFalse(Marque(2).activeSelf);
            page.Suivre("drap"); page.Suivre("absent"); Assert.AreEqual(2, suivies.Count); Assert.AreEqual("pain", page.Suivie);
            // Récrite un autre jour, la page garde la marque à la même chose, même si elle a changé de place ; la chose partie, la marque part avec.
            page.Ecrire(Trois.Reverse().ToArray()); Assert.IsTrue(Marque(1).activeSelf); page.Ecrire(new[] { Trois[1], Trois[2] }); Assert.IsTrue(Marque(0).activeSelf); Assert.IsFalse(Marque(1).activeSelf); page.Ecrire(new[] { Trois[2] }); Assert.IsNull(page.Suivie); Assert.IsFalse(Marque(0).activeSelf);
            page.Ecrire(Trois); page.Suivre("pain"); page.Oublier(); Assert.IsNull(page.Suivie); Assert.IsFalse(Marque(1).activeSelf);
        }

        // Au-dessus d'une ligne, la molette fait défiler la page : rien dans la ligne ne la retient.
        [Test] public void LaMolettePasseALaPage()
        {
            page.Ecrire(Enumerable.Range(0, 40).Select(k => Ligne("l" + k, "Ligne")).ToArray()); Assert.Greater(Contenu.rect.height, HAUTEUR); Assert.AreSame(page.gameObject, ExecuteEvents.GetEventHandler<IScrollHandler>(Rangs[7].gameObject));
            var defilement = page.GetComponent<ScrollRect>(); Assert.AreSame(Contenu, defilement.content); Contenu.anchoredPosition = new Vector2(0, 200); page.Ecrire(Enumerable.Range(0, 40).Select(k => Ligne("l" + k, "Autre")).ToArray()); Assert.AreEqual(200, Contenu.anchoredPosition.y, 0.01f, "récrite, la page reste où on la lisait");
            Assert.AreEqual(ScrollRect.ScrollbarVisibility.AutoHide, defilement.verticalScrollbarVisibility); page.Hauteur = 500; Assert.AreEqual(500, page.Hauteur, 0.01f); Assert.AreEqual(500, ((RectTransform)defilement.verticalScrollbar.transform).rect.height, 0.01f);
        }

        [Test] public void UneLigneMalFormeeEstRefusee()
        {
            void Refuse(LigneDeRegistre l) => Assert.Throws<ArgumentException>(() => page.Ecrire(new[] { l })); Refuse(Ligne("a", " ")); Refuse(Ligne(null, "Mène sans clé")); Refuse(Ligne("a", "Trop pleine", mesures: new[] { "1 kg", "2 kg", "3 kg" }));
            Assert.Throws<ArgumentException>(() => PageDeRegistre.Poser(toile.transform, "Étroite", 0, 0, 240, 100, COLONNES, null)); page.Ecrire(new LigneDeRegistre[0]); Assert.IsEmpty(Rangs); Assert.AreEqual(0, Contenu.rect.height, 0.01f);
        }

        // Une commande enfoncée se voit à son cadre épais autant qu'à sa teinte, et se relève comme elle était.
        [Test] public void UneCommandeEnfonceeSeVoitEtSeReleve()
        {
            var b = SocleInterface.Commande(toile.transform, "Construire", 0, 0, 264, null, "Montre le sol."); var levee = b.colors; Assert.AreEqual(264, ((RectTransform)b.transform).sizeDelta.x); Assert.AreEqual(264, b.GetComponentInChildren<Text>().rectTransform.sizeDelta.x);
            SocleInterface.Enfoncer(b, false); Assert.IsNull(b.transform.Find("Choisi")); SocleInterface.Enfoncer(b, true); var cadre = b.transform.Find("Choisi"); Assert.IsTrue(cadre.gameObject.activeSelf); Assert.AreEqual(4, cadre.GetComponentsInChildren<Image>().Length); Assert.AreEqual(SocleInterface.Couleur("fond"), b.colors.normalColor);
            SocleInterface.Enfoncer(b, false); Assert.IsFalse(cadre.gameObject.activeSelf); Assert.AreEqual(levee, b.colors); SocleInterface.Enfoncer(b, true); Assert.AreEqual(1, b.transform.Cast<Transform>().Count(t => t.name == "Choisi"));
        }

        [Test] public void UnBandeauEstUnFeuilletSansTitre()
        {
            var b = SocleInterface.Bandeau(toile.transform, "Les commandes", 0, 0, 600, 146); Assert.IsEmpty(b.GetComponentsInChildren<Text>()); Assert.IsEmpty(b.Cast<Transform>()); var p = SocleInterface.Panneau(toile.transform, "Les travaux", 0, 0, 600, 146); Assert.AreEqual("Les travaux", p.GetComponentInChildren<Text>().text); Assert.AreEqual(p.GetComponent<Image>().sprite, b.GetComponent<Image>().sprite);
            float haut = SocleInterface.Intertitre(p, "La réserve de grain", 24, 88, 552); Assert.Greater(haut, 20); Assert.Less(haut, 44); Assert.Throws<ArgumentException>(() => SocleInterface.Intertitre(p, " ", 0, 0, 100));
        }
    }
}
