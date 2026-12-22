using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.UI;
using UnityEngine.UI;

namespace Forge.Montagne
{
    // Ce que le joueur a en main dans la cité : le feuillet du bourg, les commandes de la ville et leur ligne d'aide. Chaque bouton
    // porte sa touche. B entre en mode construction ; C revient à la carte ; Espace suspend le temps ou le reprend. Tant que la
    // cité ne s'est pas dressée, un voile dit où l'on va.
    [RequireComponent(typeof(CiteDeMontagne))]
    public sealed class PosteDeLaCite : MonoBehaviour
    {
        public const string AIDE = "ZQSD ou les flèches : se déplacer. Molette : approcher. Clic droit tenu : tourner.";
        const float LARGEUR = 1180, HAUTEUR = 214, MARGE = 24, BOUTON = 264;

        public Canvas Toile { get; private set; }
        public Text Ligne { get; private set; }
        public PlanDeConstruction Plan { get; private set; }
        public bool Construit => Plan != null && Plan.Montre;
        public bool Voilee => voile != null; // la cité se dresse encore, ou son voile se lève
        CiteDeMontagne cite; VilleDeMontagne ville; CameraDeLaCite camera; CommandesDeVille commandes; Image voile; Text annonce; Button construire, marcher;
        readonly Dictionary<Button, ColorBlock> couleurs = new Dictionary<Button, ColorBlock>(); bool retour;

        void Start()
        {
            cite = GetComponent<CiteDeMontagne>(); ville = GetComponent<VilleDeMontagne>(); camera = ville.vue.GetComponent<CameraDeLaCite>(); commandes = new CommandesDeVille(cite.port);
            var panneau = new GameObject("Lieu").AddComponent<PanneauLieu>(); panneau.transform.SetParent(transform, false); panneau.camera = ville.vue; panneau.port = cite.port; panneau.Ouvrir(cite.cellule);
            var cabinet = gameObject.AddComponent<CabinetDeVille>(); cabinet.Initialiser(ville.vue, panneau, null); Toile = cabinet.Toile; Toile.gameObject.AddComponent<GraphicRaycaster>();
            Toile.renderMode = RenderMode.ScreenSpaceOverlay; // sur l'écran : l'anticrénelage temporel de la ville brouillerait les lettres
            if (FindFirstObjectByType<EventSystem>() == null) new GameObject("Événements de la cité", typeof(EventSystem), typeof(InputSystemUIInputModule));
            var barre = SocleInterface.Panneau(Toile.transform, "Les commandes de la cité", 0, 0, LARGEUR, HAUTEUR); barre.anchorMin = barre.anchorMax = barre.pivot = new Vector2(0.5f, 0); barre.anchoredPosition = new Vector2(0, MARGE);
            Button Commande(string nom, int rang, Action action, string phrase)
            {
                var b = SocleInterface.Commande(barre, nom, MARGE + rang * (BOUTON + 16), 86, action, phrase: phrase); var r = (RectTransform)b.transform; r.sizeDelta = new Vector2(BOUTON, r.sizeDelta.y);
                var t = b.GetComponentInChildren<Text>(true); t.rectTransform.sizeDelta = r.sizeDelta; couleurs[b] = b.colors; return b;
            }
            construire = Commande("Construire (B)", 0, Construire, "Montre les parcelles, le sol libre et celui que la pente refuse.");
            marcher = Commande("Marcher (Tab)", 1, () => camera.Basculer(), "Descend dans la rue ; la même touche remonte.");
            Commande("Vue d'ensemble (F)", 2, () => camera.VueDEnsemble(false), "Montre la ville entière, son château et la vallée.");
            Commande("Retour à la carte (C)", 3, Revenir, "Quitte la ville pour la carte de l'Europe.");
            Ligne = SocleInterface.Texte(barre, AIDE, MARGE, 150, LARGEUR - 2 * MARGE); Ligne.name = "Ligne d'aide";
            foreach (var t in barre.GetComponentsInChildren<Text>(true)) t.supportRichText = false;
            Voiler();
        }

        void Voiler()
        {
            var go = new GameObject("Voile", typeof(RectTransform), typeof(Image)); go.transform.SetParent(Toile.transform, false); voile = go.GetComponent<Image>(); voile.color = Color.black; var r = (RectTransform)go.transform; r.anchorMin = Vector2.zero; r.anchorMax = Vector2.one; r.offsetMin = r.offsetMax = Vector2.zero;
            annonce = SocleInterface.Texte(go.transform, "La cité se dresse…", 0, 0, 1200, SocleInterface.Titre); annonce.color = SocleInterface.Couleur("papier"); annonce.alignment = TextAnchor.MiddleCenter; var a = annonce.rectTransform; a.anchorMin = a.anchorMax = a.pivot = new Vector2(0.5f, 0.5f); a.anchoredPosition = Vector2.zero; a.sizeDelta = new Vector2(1500, 200);
        }

        public void Construire()
        {
            if (!cite.Batie) return;
            if (Plan == null) { Plan = new GameObject("Plan de construction").AddComponent<PlanDeConstruction>(); Plan.transform.SetParent(transform, false); Plan.Preparer(ville.reglages, cite.Site, cite.Sol); Plan.Refaire(cite.Libre); }
            Plan.Montrer(!Plan.Montre);
        }

        void Revenir() { retour = true; commandes.Retour(); }

        void Update()
        {
            if (voile != null)
            {
                if (cite.Absence != null) annonce.text = "La cité ne peut pas s'ouvrir.\n" + TexteDuMonde.Absence(cite.Absence);
                else if (cite.Batie) { var c = voile.color; c.a -= Time.unscaledDeltaTime / 0.8f; voile.color = c; annonce.color = new Color(annonce.color.r, annonce.color.g, annonce.color.b, Mathf.Clamp01(c.a * 2 - 1)); if (c.a <= 0) { Destroy(voile.gameObject); voile = null; } }
            }
            // Un retour demandé pendant une pause en vol repart dès qu'elle est finie.
            if (retour && commandes.RetourDemande) commandes.Retour();
            Marquer(construire, Construit); Marquer(marcher, camera != null && camera.Marche);
            string ligne = !cite.Batie ? "" : Construit ? DireLeSol() : camera != null && camera.Marche ? "ZQSD : marcher. Maj : presser le pas. Clic droit tenu : regarder. Tab : remonter." : AIDE; if (Ligne.text != ligne) Ligne.text = ligne;
            var k = Keyboard.current; if (k == null || camera != null && camera.automatique) return;
            if (k.bKey.wasPressedThisFrame) Construire();
            if (k.cKey.wasPressedThisFrame) Revenir();
            if (k.spaceKey.wasPressedThisFrame) commandes.Basculer();
            if (k.escapeKey.wasPressedThisFrame && Construit) Plan.Montrer(false);
        }

        // Le compte du sol est celui du monde ; seules ses unités changent.
        string DireLeSol()
        {
            var s = cite.Site; string Hectares(double m2) => (m2 / 10000).ToString("0", System.Globalization.CultureInfo.GetCultureInfo("fr-FR")) + " hectares";
            return "En clair, les parcelles libres : " + TexteDuMonde.Nombre(s.Lots.Count(cite.Libre)) + " parcelles. Sol libre au premier jour : " + Hectares(s.LibreM2) + " sur " + Hectares(s.ABatirM2) + ", dont " + Hectares(s.LibreDansLesMursM2) + " dans les murs. En rouge, la pente refuse.";
        }

        void Marquer(Button b, bool enfonce)
        {
            var c = couleurs[b]; if (enfonce) c.normalColor = c.highlightedColor = c.selectedColor = c.pressedColor;
            if (b.colors != c) b.colors = c;
        }
    }
}
