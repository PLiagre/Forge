using System;
using System.Collections.Generic;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Un arbre que le monde écrit : chaque rangée se pose à sa colonne et à sa ligne, et un trait descend de celle d'avant vers celles qui la suivent. Accomplie, une rangée se coche
    // et ses traits se dorent, sans entrer chez la suivante tant qu'une autre lui manque ; à prendre, elle est cernée et le dit ; ouverte, une jauge dit où elle en est ; fermée, elle s'éteint.
    public sealed class ArbreServi
    {
        const float LARGEUR = 92, HAUTEUR = 86, ENTRE_LES_LIGNES = 22, ENTRE_LES_COLONNES = 8, TRAIT = 2, COTE = 34, COCHE = 18, BORD = 3;
        public readonly RectTransform Cadre; readonly float largeur; readonly RectTransform dessous; readonly List<Noeud> noeuds = new List<Noeud>(); readonly List<Image> traits = new List<Image>(); int tires;
        public ArbreServi(Transform parent, float largeur) { this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Arbre", 0, 0, largeur, 0); dessous = SocleInterface.Cadre(Cadre, "Traits", 0, 0, largeur, 0); }

        // Écrit l'arbre et rend sa hauteur. `geste` : ce que fait un clic sur une rangée, avec son infobulle et son refus.
        public float Ecrire(IReadOnlyList<RangeeServie> rangees, Func<RangeeServie, Geste> geste)
        {
            int colonnes = 1, lignes = 0; var places = new Dictionary<string, RangeeServie>(); foreach (var r in rangees) { colonnes = Mathf.Max(colonnes, r.Place.Colonne + 1); lignes = Mathf.Max(lignes, r.Place.Ligne + 1); places[r.Cle] = r; }
            float large = Mathf.Min(LARGEUR, (largeur - (colonnes - 1) * ENTRE_LES_COLONNES) / colonnes), pas = colonnes == 1 ? 0 : (largeur - large) / (colonnes - 1); float X(RangeeServie r) => r.Place.Colonne * pas; float Y(RangeeServie r) => BORD + r.Place.Ligne * (HAUTEUR + ENTRE_LES_LIGNES);
            tires = 0; for (int i = 0; i < rangees.Count; i++)
            {
                var r = rangees[i]; while (noeuds.Count <= i) noeuds.Add(new Noeud(Cadre)); noeuds[i].Bouton.Montrer(true); noeuds[i].Ecrire(r, geste(r), X(r), Y(r), large);
                Relier(r.Place.Apres.ConvertAll(cle => places[cle]), a => new Vector2(X(a) + large / 2, Y(a) + HAUTEUR), new Vector2(X(r) + large / 2, Y(r)));
            }
            for (int i = rangees.Count; i < noeuds.Count; i++) noeuds[i].Bouton.Montrer(false); for (int i = 0; i < traits.Count; i++) if (traits[i].gameObject.activeSelf != i < tires) traits[i].gameObject.SetActive(i < tires);
            float h = 2 * BORD + lignes * HAUTEUR + Mathf.Max(0, lignes - 1) * ENTRE_LES_LIGNES; Cadre.sizeDelta = new Vector2(largeur, h); return h;
        }

        // De chacune de celles d'avant, un trait descend par sa colonne et rejoint les autres juste au-dessus de celle d'après ; un seul y entre. Ce qui est doré passe par-dessus.
        void Relier(List<RangeeServie> avant, Func<RangeeServie, Vector2> pied, Vector2 tete)
        {
            if (avant.Count == 0) return; Color or = SocleInterface.Couleur("or-clair"), metal = SocleInterface.Couleur("metal"); float palier = tete.y - ENTRE_LES_LIGNES / 2;
            foreach (bool doree in new[] { false, true }) foreach (var a in avant) if (a.Choisie == doree) { var p = pied(a); Tirer(p.x, p.y, p.x, palier, doree ? or : metal); if (p.x != tete.x) Tirer(p.x, palier, tete.x, palier, doree ? or : metal); }
            Tirer(tete.x, palier, tete.x, tete.y, avant.TrueForAll(a => a.Choisie) ? or : metal);
        }
        void Tirer(float xa, float ya, float xb, float yb, Color teinte)
        {
            if (tires == traits.Count) { var neuf = SocleInterface.Cadre(dessous, "Trait", 0, 0, 0, 0).gameObject.AddComponent<Image>(); neuf.raycastTarget = false; traits.Add(neuf); }
            var t = traits[tires++]; t.color = teinte; t.rectTransform.anchoredPosition = new Vector2(Mathf.Min(xa, xb) - TRAIT / 2, -(Mathf.Min(ya, yb) - TRAIT / 2)); t.rectTransform.sizeDelta = new Vector2(Mathf.Abs(xb - xa) + TRAIT, Mathf.Abs(yb - ya) + TRAIT);
        }

        sealed class Noeud
        {
            internal readonly BoutonIcone Bouton; readonly Text nom, dit; readonly Image rail, plein, cerne; readonly RawImage coche;
            internal Noeud(Transform parent)
            {
                Bouton = new BoutonIcone(parent, LARGEUR, HAUTEUR, COTE); nom = Pieces.Ecrire(Bouton.Cadre, "Nom", "", BORD, 40, 0, 29, Pieces.PETIT, Ton.Titre, TextAnchor.MiddleCenter); nom.horizontalOverflow = HorizontalWrapMode.Wrap; nom.lineSpacing = .9f;
                dit = Pieces.Ecrire(Bouton.Cadre, "État", "", BORD, 69, 0, 14, 11, Ton.Attention, TextAnchor.MiddleCenter); (rail, plein) = Feuille.PoserUneJauge(Bouton.Cadre);
                coche = SocleInterface.Cadre(Bouton.Cadre, "Accomplie", 0, 4, COCHE, COCHE).gameObject.AddComponent<RawImage>(); coche.texture = SocleInterface.Planche("AlertesEtOrdres/coche"); coche.raycastTarget = false; coche.color = SocleInterface.Couleur("mousse");
                cerne = Pieces.Habiller(Pieces.Couvrir(Bouton.Cadre, "À prendre", -BORD, -BORD, -BORD, -BORD), Plaque.Foyer);
            }
            internal void Ecrire(RangeeServie r, Geste g, float x, float y, float large)
            {
                bool fermee = r.Agir?.Refus != null, prete = r.Agir != null && !fermee; g.Icone = r.Icone; g.Libelle = null; Bouton.Cadre.sizeDelta = new Vector2(large, HAUTEUR); Bouton.Placer(x, y).Regler(g.Tenu(r.Choisie)); Bouton.Icone.rectTransform.anchoredPosition = new Vector2(0, HAUTEUR / 2 - COTE / 2 - 6);
                nom.rectTransform.sizeDelta = new Vector2(large - 2 * BORD, 29); if (nom.text != r.Nom) nom.text = r.Nom; nom.color = Pieces.Couleur(DessinServi.De(r.Ton));
                string etat = r.Cases.Count > 0 ? r.Cases[0].Texte : null; dit.gameObject.SetActive(etat != null); if (etat != null) { dit.rectTransform.sizeDelta = new Vector2(large - 2 * BORD, 14); dit.text = etat; dit.color = Pieces.Couleur(DessinServi.De(r.Cases[0].Ton)); }
                bool avance = etat == null && !fermee && r.Part != null; rail.gameObject.SetActive(avance); if (avance) { rail.rectTransform.anchoredPosition = new Vector2(10, -74); rail.rectTransform.sizeDelta = new Vector2(large - 20, 7); Feuille.Remplir(plein, large - 20, (float)r.Part.Value, Ton.Normal); }
                coche.gameObject.SetActive(r.Choisie); if (r.Choisie) coche.rectTransform.anchoredPosition = new Vector2(large - COCHE - 4, -4); cerne.gameObject.SetActive(prete);
            }
        }
    }
}
