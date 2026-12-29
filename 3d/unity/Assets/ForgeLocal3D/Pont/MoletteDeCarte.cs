using UnityEngine;

namespace Forge.Pont {
    // La molette de la carte. Un cran ne fait pas sauter la vue : il se donne peu à peu, image après image, et la vue glisse jusqu'à sa hauteur. Un geste
    // qui la laisserait au milieu du passage de la terre au papier (`SolDeCarte.DEMI_DE_LA_TERRE_KM`, `DEMI_DE_LA_FEUILLE_KM`) la porte de l'autre
    // côté, dans le sens où il va : la carte ne reste jamais entre deux images. Un geste contraire repart de la hauteur où l'on est.
    // Ne lit aucune souris et ne bouge aucune vue : rend les crans à donner à cette image (`VueDeCarte.Zoomer`).
    public sealed class MoletteDeCarte {
        // En combien de secondes se fait le gros du chemin (63 %), et sous combien de crans ce qu'il en reste se donne d'un coup.
        private const float ALLURE_S = 0.10f, DERNIER = 0.005f;
        private float reste; // les crans reçus et pas encore donnés, positifs pour s'approcher

        // `crans` : ceux que la molette vient de recevoir ; `demi` : la demi-hauteur de la vue, en km ; `secondes` : la durée de l'image.
        public float Pas(float crans, float demi, float secondes) {
            if (crans != 0f) {
                if (reste * crans < 0f) reste = 0f; reste += crans; float vers = demi * Mathf.Pow(VueDeCarte.PAS_DE_ZOOM, reste);
                if (vers > SolDeCarte.DEMI_DE_LA_TERRE_KM && vers < SolDeCarte.DEMI_DE_LA_FEUILLE_KM) reste = Mathf.Log((crans > 0f ? SolDeCarte.DEMI_DE_LA_TERRE_KM : SolDeCarte.DEMI_DE_LA_FEUILLE_KM) / demi) / Mathf.Log(VueDeCarte.PAS_DE_ZOOM);
            }
            float part = Mathf.Abs(reste) <= DERNIER ? reste : reste * (1f - Mathf.Exp(-Mathf.Max(secondes, 0f) / ALLURE_S)); reste -= part; return part;
        }
    }
}
