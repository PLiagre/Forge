using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Signes gravés propres à l'interface, jamais des armoiries attribuées à une maison.
    [RequireComponent(typeof(CanvasRenderer))]
    public sealed class EmblemeCommande : MaskableGraphic
    {
        string motif;
        public static string Motif(string nom) => nom == "Terres et comptes" ? "coffre" : nom == "Autres maisons" ? "maisons" : nom == "Menu" ? "livre"
            : nom == "Plan du bourg" ? "bourg" : nom == "Politique" ? "banniere"
            : nom == "Population" ? "foule" : nom == "Relief" ? "montagne" : nom == "Vivres" ? "gerbe" : nom == "Guerres" ? "epees"
            : nom == "Le pays" ? "couronne" : nom == "Fermer" ? "croix" : nom == "Votre maison" ? "ecu"
            : nom == BoutonDeLaVille.NOM ? "ville" : null;
        public static void Poser(Button bouton, string nom)
        {
            string motif = Motif(nom);
            if (motif == null) return;
            var objet = new GameObject("Repère " + motif, typeof(RectTransform), typeof(EmblemeCommande));
            var rect = objet.GetComponent<RectTransform>(); rect.SetParent(bouton.transform, false);
            rect.anchorMin = rect.anchorMax = new Vector2(0, .5f);
            rect.anchoredPosition = new Vector2(20, 0); rect.sizeDelta = new Vector2(18, 18);
            var signe = objet.GetComponent<EmblemeCommande>();
            signe.motif = motif; signe.color = SocleInterface.Couleur("papier"); signe.raycastTarget = false;
        }
        // Une commande de la barre du haut réduite à son motif ; son nom ne s'écrit plus, sa phrase le dit au survol.
        public static Button Icone(Transform barre, string nom, float x, System.Action action, string phrase)
        {
            string motif = Motif(nom) ?? throw new System.ArgumentException("icône sans motif : " + nom);
            var bouton = SocleInterface.Commande(barre, nom, x, 0, action, phrase: phrase);
            Reduire(bouton, motif, new Vector2(56, SocleInterface.HauteurCommande));
            return bouton;
        }
        // Un signe seul, hors de toute commande.
        public static EmblemeCommande Signe(Transform parent, string motif, float x, float y, float cote, Color couleur)
        {
            var signe = SocleInterface.Cadre(parent, "Signe", x, y, cote, cote).gameObject.AddComponent<EmblemeCommande>();
            signe.motif = motif; signe.color = couleur; signe.raycastTarget = false;
            return signe;
        }
        public void Changer(string nouveau, Color couleur) { if (motif == nouveau && color == couleur) return; motif = nouveau; color = couleur; SetVerticesDirty(); }
        // Une commande réduite à son motif : la taille donnée, aucun texte, l'icône des planches au centre, ou le signe gravé, agrandi, si aucune ne le dessine.
        internal static void Reduire(Button bouton, string motif, Vector2 taille)
        {
            bouton.GetComponent<RectTransform>().sizeDelta = taille;
            bouton.GetComponentInChildren<Text>().gameObject.SetActive(false);
            var repere = (RectTransform)bouton.transform.Find("Repère " + motif);
            repere.anchorMin = repere.anchorMax = repere.pivot = new Vector2(.5f, .5f);
            repere.anchoredPosition = Vector2.zero; repere.localScale = Vector3.one * 1.5f;
            if (Resources.Load<Texture2D>(SocleInterface.ICONES + PLANCHE + motif) == null) return;
            repere.gameObject.SetActive(false);
            var icone = SocleInterface.Icone(bouton.transform, PLANCHE + motif, 0, 0, COTE_DE_L_ICONE).rectTransform;
            icone.anchorMin = icone.anchorMax = icone.pivot = new Vector2(.5f, .5f); icone.anchoredPosition = Vector2.zero;
        }
        const string PLANCHE = "Cabinet/";
        const float COTE_DE_L_ICONE = 34;
        protected override void OnPopulateMesh(VertexHelper dessin)
        {
            dessin.Clear();
            if (motif == "livre")
            {
                Trait(dessin, -7, -6, 14, 1); Trait(dessin, -7, 6, 14, 1);
                Trait(dessin, -7, -6, 1, 13); Trait(dessin, 6, -6, 1, 13);
                Trait(dessin, 0, -6, 1, 13); Trait(dessin, -4, 2, 2, 1); Trait(dessin, 3, 2, 2, 1);
            }
            else if (motif == "coffre") // une caisse, son couvercle bombé et sa serrure
            {
                Trait(dessin, -7, -7, 14, 1); Trait(dessin, -7, -7, 1, 8); Trait(dessin, 6, -7, 1, 8);
                Trait(dessin, -7, 1, 14, 3); Trait(dessin, -6, 4, 12, 2); Trait(dessin, -1, -3, 2, 4);
            }
            else if (motif == "maisons") // deux pignons côte à côte : le toit en gradins, les murs, le seuil et la porte
                for (int x = -8; x <= 0; x += 8)
                {
                    Trait(dessin, x, -1, 8, 2); Trait(dessin, x + 1, 1, 6, 2); Trait(dessin, x + 2, 3, 4, 2); Trait(dessin, x + 3, 5, 2, 2);
                    Trait(dessin, x + 1, -7, 6, 1); Trait(dessin, x + 1, -7, 1, 6); Trait(dessin, x + 6, -7, 1, 6); Trait(dessin, x + 3, -7, 2, 3);
                }
            else if (motif == "bourg")
            {
                Trait(dessin, -7, -7, 14, 2); Trait(dessin, -7, -5, 3, 11);
                Trait(dessin, 4, -5, 3, 11); Trait(dessin, -4, 0, 8, 2);
                Trait(dessin, -1, -5, 2, 3);
            }
            else if (motif == "banniere")
            {
                Trait(dessin, -5, -8, 2, 16); Trait(dessin, -3, 1, 10, 6);
                Trait(dessin, -7, -8, 6, 1);
            }
            else if (motif == "foule")
            {
                Trait(dessin, -8, -7, 4, 5); Trait(dessin, -2, -7, 4, 7); Trait(dessin, 4, -7, 4, 5);
                Trait(dessin, -7, -1, 2, 2); Trait(dessin, -1, 2, 2, 3); Trait(dessin, 5, -1, 2, 2);
            }
            else if (motif == "montagne") // deux cimes en zigzag (la plus haute à gauche) posées sur une ligne de sol
            {
                Trait(dessin, -8, -7, 16, 2);
                Oblique(dessin, -8, -5, -3, 6, 2); Oblique(dessin, -3, 6, 2, -1, 2);
                Oblique(dessin, 2, -1, 5, 4, 2); Oblique(dessin, 5, 4, 8, -5, 2);
            }
            else if (motif == "gerbe") // quatre tiges en éventail depuis le pied, un épi épaissi au sommet de chacune et un lien au tiers bas
            {
                Oblique(dessin, 0, -7, -6.75f, 3, 2); Oblique(dessin, 0, -7, -2.25f, 4, 2);
                Oblique(dessin, 0, -7, 2.25f, 4, 2); Oblique(dessin, 0, -7, 6.75f, 3, 2);
                Trait(dessin, -8.25f, 3, 3, 4); Trait(dessin, -3.75f, 4, 3, 4);
                Trait(dessin, 0.75f, 4, 3, 4); Trait(dessin, 5.25f, 3, 3, 4);
                Trait(dessin, -5, -4, 10, 2);
            }
            else if (motif == "epees") // deux épées croisées en X : la lame oblique, la garde en travers, la poignée et le pommeau de chacune
            {
                Oblique(dessin, -4, -4, 7, 7, 2.4f); Oblique(dessin, -5.8f, -2.2f, -2.2f, -5.8f, 2);
                Oblique(dessin, -4, -4, -6.5f, -6.5f, 2); Trait(dessin, -8, -8, 3, 3);
                Oblique(dessin, 4, -4, -7, 7, 2.4f); Oblique(dessin, 5.8f, -2.2f, 2.2f, -5.8f, 2);
                Oblique(dessin, 4, -4, 6.5f, -6.5f, 2); Trait(dessin, 5, -8, 3, 3);
            }
            else if (motif == "couronne") // un bandeau, trois fleurons au-dessus (au milieu et aux deux bords) et une pierre au centre
            {
                Trait(dessin, -7, -4, 14, 3);
                Trait(dessin, -7, -1, 2, 5); Trait(dessin, -1, -1, 2, 5); Trait(dessin, 5, -1, 2, 5);
                Trait(dessin, -1, -3, 2, 2);
            }
            else if (motif == "hausse" || motif == "baisse") // un triangle qui monte ou qui descend
            {
                float bout = motif == "hausse" ? 4 : -4; int i = dessin.currentVertCount; var milieu = rectTransform.rect.center;
                foreach (var p in new[] { new Vector2(-5, -bout), new Vector2(5, -bout), new Vector2(0, bout) }) dessin.AddVert(milieu + p, color, Vector2.zero);
                dessin.AddTriangle(i, i + 1, i + 2);
            }
            else if (motif == "ralentir" || motif == "accelerer") // deux pointes qui se suivent, vers la gauche ou la droite
            {
                var milieu = rectTransform.rect.center; float vers = motif == "accelerer" ? 1 : -1;
                foreach (float x in new[] { -8f, 1f })
                {
                    int i = dessin.currentVertCount; float dos = vers > 0 ? x : x + 7, bout = vers > 0 ? x + 7 : x;
                    foreach (var p in new[] { new Vector2(dos, -8), new Vector2(dos, 8), new Vector2(bout, 0) }) dessin.AddVert(milieu + p, color, Vector2.zero);
                    dessin.AddTriangle(i, i + 1, i + 2);
                }
            }
            else if (motif == "croix") // deux diagonales épaisses qui se croisent au centre
            {
                Oblique(dessin, -6, -6, 6, 6, 2.4f); Oblique(dessin, -6, 6, 6, -6, 2.4f);
            }
            else if (motif == "ecu") // le contour d'un blason vide : le haut droit, les flancs, puis la pointe en bas
            {
                Trait(dessin, -6, 6, 12, 2); Trait(dessin, -6, -1, 2, 7); Trait(dessin, 4, -1, 2, 7);
                Oblique(dessin, -5, -1, 0, -7, 2); Oblique(dessin, 5, -1, 0, -7, 2);
            }
        }
        // Un trait épais entre deux points : le quadrilatère tourné qui les joint.
        void Oblique(VertexHelper dessin, float x1, float y1, float x2, float y2, float epaisseur)
        {
            var sens = new Vector2(x2 - x1, y2 - y1).normalized; var cote = new Vector3(-sens.y, sens.x) * (epaisseur / 2);
            var a = new Vector3(x1, y1); var b = new Vector3(x2, y2); int i = dessin.currentVertCount;
            dessin.AddVert(a - cote, color, Vector2.zero); dessin.AddVert(a + cote, color, Vector2.zero);
            dessin.AddVert(b + cote, color, Vector2.zero); dessin.AddVert(b - cote, color, Vector2.zero);
            dessin.AddTriangle(i, i + 1, i + 2); dessin.AddTriangle(i, i + 2, i + 3);
        }
        void Trait(VertexHelper dessin, float x, float y, float largeur, float hauteur)
        {
            int i = dessin.currentVertCount;
            dessin.AddVert(new Vector3(x, y), color, Vector2.zero);
            dessin.AddVert(new Vector3(x, y + hauteur), color, Vector2.zero);
            dessin.AddVert(new Vector3(x + largeur, y + hauteur), color, Vector2.zero);
            dessin.AddVert(new Vector3(x + largeur, y), color, Vector2.zero);
            dessin.AddTriangle(i, i + 1, i + 2); dessin.AddTriangle(i, i + 2, i + 3);
        }
    }
}
