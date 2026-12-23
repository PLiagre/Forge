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
    // Ce que le joueur a en main dans la cité : le feuillet du bourg, celui des travaux, les commandes de la ville et leur ligne
    // d'aide. Chaque bouton porte sa touche. Un clic choisit un passant, une maison, le château ou les murs, et une parcelle libre en mode
    // construction ; B entre dans ce mode ; C revient à la carte ; Espace suspend le temps ou le reprend. Tant que la cité ne s'est pas
    // dressée, un voile dit où l'on va.
    [RequireComponent(typeof(CiteDeMontagne))]
    public sealed class PosteDeLaCite : MonoBehaviour
    {
        public const string AIDE = "ZQSD ou les flèches : se déplacer. Molette : approcher. Clic droit tenu : tourner. Clic : un passant, une maison, le château, les murs.";
        const float LARGEUR = 1180, HAUTEUR = 214, MARGE = 24, BOUTON = 264;

        public Canvas Toile { get; private set; }
        public Text Ligne { get; private set; }
        public PlanDeConstruction Plan { get; private set; }
        public FeuilletDesTravaux Travaux { get; private set; } // nul tant que la cité ne s'est pas dressée
        public FeuilletDesGens Habitants { get; private set; }  // de même
        public bool Construit => Plan != null && Plan.Montre;
        public bool Voilee => voile != null; // la cité se dresse encore, ou son voile se lève
        CiteDeMontagne cite; VilleDeMontagne ville; CameraDeLaCite camera; CommandesDeVille commandes; Image voile; Text annonce; Button construire, marcher; RectTransform bourgAffiche, barre;
        readonly Dictionary<Button, ColorBlock> couleurs = new Dictionary<Button, ColorBlock>(); bool retour;

        void Start()
        {
            cite = GetComponent<CiteDeMontagne>(); ville = GetComponent<VilleDeMontagne>(); camera = ville.vue.GetComponent<CameraDeLaCite>(); commandes = new CommandesDeVille(cite.port);
            var cabinet = gameObject.AddComponent<CabinetDeVille>(); cabinet.Initialiser(ville.vue, null, null, DireLeBourg); Toile = cabinet.Toile; bourgAffiche = cabinet.FeuilletDuBourg; Toile.gameObject.AddComponent<GraphicRaycaster>();
            Toile.renderMode = RenderMode.ScreenSpaceOverlay; // sur l'écran : l'anticrénelage temporel de la ville brouillerait les lettres
            if (FindFirstObjectByType<EventSystem>() == null) new GameObject("Événements de la cité", typeof(EventSystem), typeof(InputSystemUIInputModule));
            barre = SocleInterface.Panneau(Toile.transform, "Les commandes de la cité", 0, 0, LARGEUR, HAUTEUR); barre.anchorMin = barre.anchorMax = barre.pivot = new Vector2(0.5f, 0); barre.anchoredPosition = new Vector2(0, MARGE);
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
            if (Travaux == null) return;
            if (!trace) { Plan.Refaire(cite.Libre); trace = true; }
            Plan.Montrer(!Plan.Montre);
        }
        bool trace; // le plan dit la ville telle qu'elle est ; il ne se refait que s'il a servi

        // La cité est dressée : son plan et son feuillet des travaux la suivent.
        void Ouvrir()
        {
            Plan = new GameObject("Plan de construction").AddComponent<PlanDeConstruction>(); Plan.transform.SetParent(transform, false); Plan.Preparer(ville.reglages, cite.Site, cite.Sol);
            Travaux = gameObject.AddComponent<FeuilletDesTravaux>(); Travaux.Preparer(cite, this); Habitants = gameObject.AddComponent<FeuilletDesGens>(); Habitants.Preparer(cite, ville, Toile, bourgAffiche, barre); if (voile != null) voile.transform.SetAsLastSibling();
            cite.Change += () => { if (trace) Plan.Refaire(cite.Libre); };
        }

        CiteLue ditDe; string bourg;
        string DireLeBourg() { if (cite == null || cite.Etat == null || cite.Site == null) return null; if (!ReferenceEquals(cite.Etat, ditDe)) { ditDe = cite.Etat; bourg = FeuilletDesTravaux.DireLeBourg(ditDe, cite.Site); } return bourg; }

        // Un clic de la souris dans la ville : le passant qu'il touche, ou celui des bâtiments. Une maison dit qui l'habite, et ce qu'on peut
        // en faire. Hors du mode construction, une parcelle libre ne se voit pas : elle ne se choisit pas non plus. Celui qui marche dans la
        // rue regarde les gens et les maisons ; il ne bâtit pas.
        public void Cliquer(Vector2 ecran)
        {
            if (Travaux == null) return; var vue = ville.vue; var rayon = vue.ScreenPointToRay(ecran); bool sol = camera.SousLaSouris(ecran, out var p); var cible = cite.Viser(rayon, sol ? p : (Vector3?)null, out float loin);
            var passant = cite.Rues != null ? cite.Rues.Viser(rayon, loin, 2 * Mathf.Tan(vue.fieldOfView * Mathf.Deg2Rad / 2) / vue.pixelHeight) : null; if (passant != null) { Travaux.Viser(null); Habitants.Suivre(passant); return; }
            if (cible is (ClientCite.MAISON, int lot) && !Construit && cite.Libre(cite.Site.Lots[lot])) cible = null; if (cible is (ClientCite.MAISON, int maison) && cite.MaisonSur(maison) != null) Habitants.Ouvrir(maison); else Habitants.Fermer();
            Travaux.Viser(camera.Marche ? null : cible);
        }

        // Tourne la vue vers ces traits et recule assez pour les voir tous.
        public void Cadrer(List<Vector2[]> traits)
        {
            Vector2 bas = traits[0][0], haut = bas; foreach (var trait in traits) foreach (var p in trait) { bas = Vector2.Min(bas, p); haut = Vector2.Max(haut, p); }
            Vector2 m = (bas + haut) / 2; camera.Aller(new Vector3(m.x, 0, m.y), camera.Cap, 38, (haut - bas).magnitude * 1.05f + 40);
        }

        void Revenir() { retour = true; commandes.Retour(); }

        void Update()
        {
            if (voile != null)
            {
                if (cite.Absence != null) annonce.text = "La cité ne peut pas s'ouvrir.\n" + TexteDuMonde.Absence(cite.Absence);
                else if (cite.Batie) { var c = voile.color; c.a -= Time.unscaledDeltaTime / 0.8f; voile.color = c; annonce.color = new Color(annonce.color.r, annonce.color.g, annonce.color.b, Mathf.Clamp01(c.a * 2 - 1)); if (c.a <= 0) { Destroy(voile.gameObject); voile = null; } }
            }
            if (Travaux == null && cite.Batie) Ouvrir();
            // Un retour demandé pendant une pause en vol repart dès qu'elle est finie.
            if (retour && commandes.RetourDemande) commandes.Retour();
            Marquer(construire, Construit); Marquer(marcher, camera != null && camera.Marche);
            string ligne = !cite.Batie ? "" : cite.Absence != null ? "La ville ne suit plus le monde. " + TexteDuMonde.Absence(cite.Absence) : Construit ? DireLeSol() : camera != null && camera.Marche ? "ZQSD : marcher. Maj : presser le pas. Clic droit tenu : regarder. Tab : remonter." : AIDE; if (Ligne.text != ligne) Ligne.text = ligne;
            var souris = Mouse.current; if (souris != null && souris.leftButton.wasPressedThisFrame && !(camera != null && camera.automatique) && !(EventSystem.current != null && EventSystem.current.IsPointerOverGameObject())) Cliquer(souris.position.ReadValue());
            var k = Keyboard.current; if (k == null || camera != null && camera.automatique) return;
            if (k.bKey.wasPressedThisFrame) Construire();
            if (k.cKey.wasPressedThisFrame) Revenir();
            if (k.spaceKey.wasPressedThisFrame) commandes.Basculer();
            if (k.escapeKey.wasPressedThisFrame && Travaux != null) { if (Travaux.Cible != null || Habitants.Ouvert) { Travaux.Viser(null); Habitants.Fermer(); } else if (Construit) Plan.Montrer(false); }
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
