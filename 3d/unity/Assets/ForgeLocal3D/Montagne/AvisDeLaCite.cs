using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne
{
    // L'avis : une bande posée sur la barre des commandes dit le feu qui vient de prendre ou la fièvre qui vient de partir, le plus récent
    // d'abord. « Voir » y mène ; la croix la range, et le précédent paraît. Le monde dit lesquels sont récents ; la bande laisse seulement le
    // temps de la lire.
    public sealed class AvisDeLaCite : MonoBehaviour
    {
        public const string VOIR = "Voir";
        const float MARGE = 24, BORD = 10, ECART = 8, SCEAU = 28, BOUTON = 120, HAUTEUR = SocleInterface.HauteurCommande + 2 * BORD;
        public const float TENUE = 20; // en secondes : ce qu'un avis reste au moins, quand les jours passent plus vite qu'on ne lit

        public AvisLu Montre { get; private set; } // nul : rien à dire
        public string Texte => Montre == null ? "" : phrase.text;
        public RectTransform Bande { get; private set; }
        public Button Voir { get; private set; }
        public Button Ranger { get; private set; }

        CiteDeMontagne cite; RectTransform socle; Text phrase; float depuis, assise; readonly HashSet<(string sorte, long tick, string nom)> ranges = new HashSet<(string, long, string)>();

        // `socle` : ce qui porte la barre des commandes au bas de l'écran ; il grandit avec la bande, et les feuillets s'arrêtent au-dessus de lui.
        public void Preparer(CiteDeMontagne cite, PosteDeLaCite poste, RectTransform socle)
        {
            this.cite = cite; this.socle = socle; assise = socle.sizeDelta.y; Bande = SocleInterface.Bandeau(socle, "L'avis", 0, 0, 0, HAUTEUR); SocleInterface.Sceau(Bande, MARGE, (HAUTEUR - SCEAU) / 2);
            phrase = SocleInterface.Texte(Bande, "", MARGE + SCEAU + 2 * BORD, (HAUTEUR - SocleInterface.Corps * 1.4f) / 2, 0); phrase.name = "Ce qui vient d'arriver"; phrase.color = SocleInterface.Couleur("sang"); phrase.supportRichText = false; phrase.horizontalOverflow = HorizontalWrapMode.Overflow;
            Voir = SocleInterface.Commande(Bande, VOIR, 0, BORD, BOUTON, () => poste.Montrer(cite.Contours(Montre), cite.Face(Montre)), "Mène la vue à cet endroit et l'entoure.");
            Ranger = SocleInterface.Croix(Bande, () => { ranges.Add(Cle(Montre)); Montrer(null); }, "Range cet avis."); Bande.gameObject.SetActive(false);
        }

        static (string, long, string) Cle(AvisLu a) => (a.Sorte, a.Tick, a.Nom);

        // Celui qu'il faut montrer : le plus récent que le joueur n'a pas rangé. Celui qu'il lit reste `TENUE` secondes, même si le monde n'en
        // parle plus : il se lit alors sans son jour ; un plus récent prend sa place. `lu` : depuis combien de secondes `montre` se lit.
        public static AvisLu Choisir(IReadOnlyList<AvisLu> servis, ICollection<(string sorte, long tick, string nom)> ranges, AvisLu montre, float lu)
        {
            var neuf = servis.FirstOrDefault(a => !ranges.Contains(Cle(a))); return neuf == null && montre != null && lu < TENUE && !ranges.Contains(Cle(montre)) ? montre : neuf;
        }

        void Update() { if (cite != null && cite.Etat != null) Montrer(Choisir(cite.Etat.Avis, ranges, Montre, Time.realtimeSinceStartup - depuis)); }

        void Montrer(AvisLu a)
        {
            if (a != null && (Montre == null || Cle(a) != Cle(Montre))) depuis = Time.realtimeSinceStartup; Montre = a; bool la = a != null;
            if (Bande.gameObject.activeSelf != la) { Bande.gameObject.SetActive(la); socle.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, la ? assise + ECART + HAUTEUR : assise); }
            if (!la) return; string dit = MotsDuPlan.Prevenir(a, cite.Etat.Avis.Contains(a)); if (phrase.text == dit) return;
            // Les deux boutons suivent la phrase, et la bande s'arrête après eux.
            phrase.text = dit; float x = phrase.rectTransform.anchoredPosition.x + Mathf.Ceil(phrase.preferredWidth * 1.08f) + MARGE; void Poser(Button b) { var r = (RectTransform)b.transform; r.anchoredPosition = new Vector2(x, -BORD); x += r.sizeDelta.x + BORD; }
            Poser(Voir); Poser(Ranger); Bande.SetSizeWithCurrentAnchors(RectTransform.Axis.Horizontal, x);
        }
    }
}
