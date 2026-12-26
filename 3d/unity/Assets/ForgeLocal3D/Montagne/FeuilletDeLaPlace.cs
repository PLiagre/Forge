using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne
{
    // « Cette place » : à côté du devis, ce que l'endroit vaudrait une fois le chantier fini. Cinq mots, avec la pastille que les vues du plan
    // leur donnent, puis ce que ça change alentour et pour toute la ville. D'un puits qu'on creuse : son eau, et ceux qu'il servirait.
    public sealed class FeuilletDeLaPlace
    {
        public const string TITRE = "Cette place"; public const float LARGEUR = 380; const float MARGE = 24, HAUT = 88, PLACE = LARGEUR - 2 * MARGE;
        readonly RectTransform cadre; readonly List<LigneDeLegende> lignes = new List<LigneDeLegende>(); readonly Text texte; EndroitLu ecrit;
        public RectTransform Feuillet => cadre;
        public bool Montre => cadre.gameObject.activeSelf;
        public string Texte => Montre ? string.Join("\n", cadre.GetComponentsInChildren<Text>().Select(t => t.text)) : "";

        // `droite` : à combien du bord droit de l'écran il se tient.
        public FeuilletDeLaPlace(Transform toile, float droite)
        {
            cadre = SocleInterface.Panneau(toile, TITRE, 0, 0, LARGEUR, 200); cadre.anchorMin = cadre.anchorMax = cadre.pivot = new Vector2(1, 1); cadre.anchoredPosition = new Vector2(-droite, -MARGE);
            for (int k = 0; k < ClientQuartiers.VUES; k++) lignes.Add(new LigneDeLegende(cadre, MARGE, PLACE, Color.clear)); texte = SocleInterface.Texte(cadre, "", MARGE, HAUT, PLACE); texte.name = "Ce que ça change"; texte.supportRichText = false; cadre.gameObject.SetActive(false);
        }

        // Nul : rien à en dire.
        public void Montrer(EndroitLu e)
        {
            if (Montre != (e != null)) cadre.gameObject.SetActive(e != null); if (e == null || ReferenceEquals(e, ecrit)) return; ecrit = e; var mots = MotsDuPlan.DeLEndroit(e); float y = HAUT;
            for (int k = 0; k < lignes.Count; k++) { bool la = k < mots.Count; lignes[k].Visible = la; if (!la) continue; lignes[k].Teindre(SocleInterface.TeintesDuPlan[mots[k].classe]); lignes[k].Ecrire(y, mots[k].quoi, mots[k].mot); y += LigneDeLegende.HAUTEUR; }
            texte.text = MotsDuPlan.DireLEndroit(e); texte.rectTransform.anchoredPosition = new Vector2(MARGE, -(y + 8)); float haut = Mathf.Ceil(texte.preferredHeight * 1.1f) + 2; texte.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, haut); cadre.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, y + 8 + haut + MARGE);
        }

        // Le monde fait le compte d'une autre place : le feuillet reste, ses mots s'effacent.
        public void Attendre() { if (!Montre || ecrit == null) return; ecrit = null; foreach (var l in lignes) { l.Teindre(SocleInterface.Couleur("papier")); l.Dire(""); } texte.text = ""; }
    }
}
