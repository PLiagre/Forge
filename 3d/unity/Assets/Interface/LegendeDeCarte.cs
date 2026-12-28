using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // En bas à droite de la carte : un bouton par mode, et au-dessus la légende de celui qui se montre : son nom, l'unité de ses bornes, ses teintes et ce
    // qu'elles veulent dire. Un mode dont les teintes se lisent seules (les pays) n'en a pas. Ce que le mode montre et ce que ses données disent se lit au
    // survol, du bouton comme de la légende.
    public sealed class LegendeDeCarte
    {
        public const string BANDE = "Modes de la carte", NOM = "Légende du mode", ECHELLE = "Échelle du mode", ETIQUETTE = "Étiquette ", ICONES = "ModesDeCarte/";
        public const float LARGEUR = 264, PAS = 37, BORD = 6, LARGEUR_DE_LA_BANDE = 5 * PAS - 2, ECART_DES_ETIQUETTES = 6, PLEINE = LARGEUR - 2 * MARGE;
        const float MARGE = 10, HAUT_DE_L_ECHELLE = 29, HAUTEUR_D_ECHELLE = 10, HAUT_DES_ETIQUETTES = 41, HAUTEUR_D_ETIQUETTE = 16;

        public readonly RectTransform Bande, Cadre; public readonly Text Titre, Unite, Message; public readonly RawImage Echelle; public readonly Infobulle Bulle;
        readonly Dictionary<ModeDeCarte, BoutonIcone> boutons = new Dictionary<ModeDeCarte, BoutonIcone>(); readonly Action<ModeDeCarte> choisir; readonly Func<ModeDeCarte, Bulle> dire;
        readonly Texture2D teintes; readonly List<Text> etiquettes = new List<Text>(); int montrees;

        // L'échelle montrée ; nulle quand la légende écrit un message, ou ne se montre pas.
        public EchelleDuMode EchelleMontree { get; private set; }
        // Ses étiquettes, de gauche à droite.
        public IReadOnlyList<Text> Etiquettes => etiquettes.Take(montrees).ToList();
        public BoutonIcone BoutonDu(ModeDeCarte mode) => boutons[mode];
        public static string Planche(ModeDeCarte mode) => ICONES + mode.ToString().ToLowerInvariant();

        // `dire` : l'infobulle d'un mode, composée au moment où elle se montre.
        public LegendeDeCarte(Transform toile, Action<ModeDeCarte> choisir, Func<ModeDeCarte, Bulle> dire)
        {
            this.choisir = choisir; this.dire = dire; Bande = Pieces.Ancrer(SocleInterface.Cadre(toile, BANDE, 0, 0, LARGEUR_DE_LA_BANDE, Pieces.BOUTON), Pieces.BAS_DROITE, BORD, BORD);
            Cadre = Pieces.Panneau(toile, NOM, Pieces.BAS_DROITE, BORD, 2 * BORD + Pieces.BOUTON, LARGEUR, 62); Bulle = Cadre.gameObject.AddComponent<Infobulle>();
            Titre = Pieces.Ecrire(Cadre, "Titre", "", MARGE, 4, 160, 22, Pieces.CORPS, Ton.Section, serif: true); Unite = Pieces.Ecrire(Cadre, "Unité", "", MARGE, 4, PLEINE, 22, Pieces.PETIT, Ton.Sourd, TextAnchor.MiddleRight);
            Message = Pieces.Ecrire(Cadre, "Message", "", MARGE, HAUT_DE_L_ECHELLE - 3, PLEINE, 0, Pieces.PETIT, Ton.Sourd, TextAnchor.UpperLeft); Message.horizontalOverflow = HorizontalWrapMode.Wrap;
            Echelle = SocleInterface.Cadre(Cadre, ECHELLE, MARGE, HAUT_DE_L_ECHELLE, PLEINE, HAUTEUR_D_ECHELLE).gameObject.AddComponent<RawImage>(); Echelle.raycastTarget = false;
            teintes = new Texture2D(256, 1, TextureFormat.RGBA32, false) { name = ECHELLE, wrapMode = TextureWrapMode.Clamp }; Echelle.texture = teintes; int i = 0;
            foreach (ModeDeCarte mode in Enum.GetValues(typeof(ModeDeCarte))) boutons[mode] = new BoutonIcone(Bande, PAS - 2, Pieces.BOUTON, 24).Placer(PAS * i++, 0);
            // L'infobulle d'un mode se pose hors de la légende, qu'elle explique.
            foreach (var bouton in boutons.Values) bouton.Bulle.eviter = Cadre;
            Tenir(default); Cadre.gameObject.SetActive(false);
        }

        // Le bouton du mode qui se montre est tenu, et lui seul.
        public void Tenir(ModeDeCarte choisi)
        {
            foreach (var paire in boutons) { var mode = paire.Key; paire.Value.Regler(new Geste(mode.ToString(), Planche(mode), () => choisir(mode), dire(mode)).Tenu(mode == choisi)); paire.Value.Bulle.lire = () => dire(mode); }
            Bulle.lire = () => dire(choisi);
        }

        // La légende du mode : son échelle, ou quelques mots quand il n'en a pas. Ni l'une ni les autres : elle ne se montre pas.
        public void Ecrire(ModeDeCarte mode, EchelleDuMode echelle, string message)
        {
            EchelleMontree = echelle; bool montree = echelle != null || !string.IsNullOrEmpty(message); if (Cadre.gameObject.activeSelf != montree) Cadre.gameObject.SetActive(montree); montrees = echelle == null ? 0 : echelle.Etiquettes.Count;
            Titre.text = mode.ToString(); Unite.text = echelle?.Unite ?? ""; Message.gameObject.SetActive(echelle == null); Message.text = message ?? ""; Echelle.gameObject.SetActive(echelle != null);
            while (etiquettes.Count < montrees) etiquettes.Add(Pieces.Ecrire(Cadre, ETIQUETTE + (etiquettes.Count + 1), "", 0, HAUT_DES_ETIQUETTES, 0, HAUTEUR_D_ETIQUETTE, Pieces.PETIT)); for (int k = 0; k < etiquettes.Count; k++) etiquettes[k].gameObject.SetActive(k < montrees);
            float hauteur = HAUT_DES_ETIQUETTES + HAUTEUR_D_ETIQUETTE + 5;
            if (echelle == null) { float h = Mathf.Ceil(Message.preferredHeight); Message.rectTransform.sizeDelta = new Vector2(PLEINE, h); hauteur = HAUT_DE_L_ECHELLE + h + 5; }
            else { Teindre(echelle); for (int k = 0; k < montrees; k++) { var (x, large, place) = Place(echelle, k); etiquettes[k].text = echelle.Etiquettes[k]; etiquettes[k].alignment = place; etiquettes[k].rectTransform.anchoredPosition = new Vector2(MARGE + x, -HAUT_DES_ETIQUETTES); etiquettes[k].rectTransform.sizeDelta = new Vector2(large, HAUTEUR_D_ETIQUETTE); } }
            Cadre.sizeDelta = new Vector2(LARGEUR, hauteur);
        }

        // Où s'écrit la k-ième étiquette : sous des paliers, centrée sur la limite de ses deux pastilles ; sous des pastilles, au milieu de la sienne ; sous un dégradé, à ses deux
        // bouts et en son milieu.
        static (float x, float largeur, TextAnchor place) Place(EchelleDuMode e, int k)
        {
            if (e.Paliers) { float pas = PLEINE / e.Teintes.Count; return ((k + .5f) * pas, pas, TextAnchor.MiddleCenter); }
            float tiers = PLEINE / 3; return (k * tiers, tiers, !e.Degrade || k == 1 ? TextAnchor.MiddleCenter : k == 0 ? TextAnchor.MiddleLeft : TextAnchor.MiddleRight);
        }

        // Les étiquettes montrées tiennent-elles côte à côte, dans la légende, sans se toucher ?
        public bool Tient()
        {
            float fin = float.NegativeInfinity;
            foreach (var t in Etiquettes)
            {
                float large = t.preferredWidth, x = t.rectTransform.anchoredPosition.x, pleine = t.rectTransform.sizeDelta.x, debut = t.alignment == TextAnchor.MiddleLeft ? x : t.alignment == TextAnchor.MiddleRight ? x + pleine - large : x + (pleine - large) / 2;
                if (debut < fin + ECART_DES_ETIQUETTES || debut < 2 || debut + large > LARGEUR - 2) return false; fin = debut + large;
            }
            return true;
        }

        // Les teintes fondues sur toute la largeur, ou une pastille égale par teinte.
        void Teindre(EchelleDuMode e)
        {
            int n = teintes.width; var pixels = new Color[n]; var t = e.Teintes;
            for (int i = 0; i < n; i++)
            {
                float u = (i + .5f) / n; if (!e.Degrade) { pixels[i] = t[Math.Min(t.Count - 1, (int)(u * t.Count))]; continue; }
                float p = u * (t.Count - 1); int a = Math.Min(t.Count - 2, (int)p); pixels[i] = Color.Lerp(t[a], t[a + 1], p - a);
            }
            teintes.filterMode = e.Degrade ? FilterMode.Bilinear : FilterMode.Point; teintes.SetPixels(pixels); teintes.Apply(false);
        }
        public void Detruire() => Pieces.Detruire(teintes);
    }
}
