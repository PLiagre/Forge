using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Un camp tel que la fenêtre d'une bataille le montre : ses armes, son nom, son chef, et ce qu'il est (assaillant ou défenseur, vainqueur ou vaincu). `Livree` : la couleur que
    // portent ses gens ; elle teinte son côté. `Eteint` : le camp vaincu perd ses couleurs. `SigneDuChef` : nul quand le chef n'est pas sur le champ en personne.
    sealed class CampMontre { public string Nom, Chef, SigneDuChef, Signe, Dit; public Texture Ecu; public Color Livree; public Ton Ton = Ton.Normal; public bool Eteint; public Bulle Bulle; }

    // Un nombre de chaque camp, sur une ligne.
    sealed class LigneDeCamps { public string Icone, Mot; public long Gauche, Droite; public Color TeinteGauche, TeinteDroite; public Bulle Bulle; }

    // Les pièces d'une bataille, un camp de chaque côté : la bande où ils se font face, la barre de leurs forces, et leurs nombres en miroir, qui se comparent d'un coup d'œil.
    static class PiecesDeBataille
    {
        static RawImage Signe(Transform parent, string nom, float x, float y, float cote, float haut = 0) { var i = SocleInterface.Cadre(parent, nom, x, y, cote, haut > 0 ? haut : cote).gameObject.AddComponent<RawImage>(); i.raycastTarget = false; return i; }
        static void Detacher(Text texte) { var o = texte.gameObject.AddComponent<Shadow>(); o.effectColor = new Color(0, 0, 0, .8f); o.effectDistance = new Vector2(1, -1); }
        static Image Lavis(Transform parent, string nom, float x, float largeur, float hauteur, bool versLaGauche)
        {
            var image = Pieces.Habiller(SocleInterface.Cadre(parent, nom, x, 1, largeur, hauteur), Plaque.Lavis); var r = image.rectTransform; if (versLaGauche) { r.pivot = new Vector2(1, 1); r.localScale = new Vector3(-1, 1, 1); } return image;
        }

        // Un émail tel qu'un texte clair s'y lit : les métaux et les couleurs vives s'assourdissent.
        static Color Fond(Color livree, bool eteint) { Color.RGBToHSV(livree, out float teinte, out float vive, out float claire); return Color.HSVToRGB(teinte, eteint ? vive * .25f : vive, Mathf.Min(claire, eteint ? .30f : .56f)); }
        // Les couleurs des barres des deux camps : assez claires pour le fond sombre, et jamais les mêmes.
        public static (Color gauche, Color droite) Teintes(Color gauche, Color droite)
        {
            Color papier = SocleInterface.Couleur("papier"), g = Color.Lerp(gauche, papier, .16f), d = Color.Lerp(droite, papier, .16f); float ecart = Mathf.Abs(g.r - d.r) + Mathf.Abs(g.g - d.g) + Mathf.Abs(g.b - d.b); return (g, ecart < .45f ? Color.Lerp(d, papier, .55f) : d);
        }

        // Les deux camps face à face, chacun sur sa livrée, ses armes au bord ; entre eux, ce qui les oppose ou ce qui les a départagés.
        internal sealed class BandeDesCamps
        {
            internal const float HAUTEUR = 118; const float ECU = 68, BORD = 20, ENTRE = 16, ROLE = 20, SIGNE = 56, MILIEU = 92;
            sealed class Cote { internal RectTransform Cadre; internal Image Lavis; internal RawImage Ecu, Role; internal Text Nom, Chef, Dit; internal Infobulle Bulle; internal float Debut, Place; internal bool Droite; internal RawImage EnPersonne; }

            internal readonly RectTransform Cadre; readonly Cote[] cotes = new Cote[2]; readonly RawImage signe; readonly Text mot; readonly Infobulle bulle; readonly float moitie;

            internal BandeDesCamps(RectTransform parent, float largeur)
            {
                moitie = largeur / 2; Cadre = SocleInterface.Cadre(parent, "Les deux camps", 0, 0, largeur, HAUTEUR); Pieces.Habiller(Cadre, Plaque.Rail, true); for (int n = 0; n < 2; n++) cotes[n] = Poser(n == 1);
                var centre = SocleInterface.Cadre(Cadre, "Entre eux", moitie - MILIEU / 2, 0, MILIEU, HAUTEUR); var surface = centre.gameObject.AddComponent<Image>(); surface.color = Color.clear; bulle = centre.gameObject.AddComponent<Infobulle>(); signe = Signe(centre, "Signe", (MILIEU - SIGNE) / 2, 0, SIGNE); mot = Pieces.Ecrire(centre, "Mot", "", 0, 84, MILIEU, 20, Pieces.CORPS, Ton.Titre, TextAnchor.MiddleCenter); Detacher(mot);
            }
            Cote Poser(bool droite)
            {
                var c = new Cote { Cadre = SocleInterface.Cadre(Cadre, droite ? "Camp de droite" : "Camp de gauche", droite ? moitie : 0, 0, moitie, HAUTEUR) }; c.Lavis = Lavis(c.Cadre, "Livrée", 1, moitie - 1, HAUTEUR - 2, droite); c.Lavis.raycastTarget = true; c.Bulle = c.Lavis.gameObject.AddComponent<Infobulle>();
                float haut = ECU * Blasons.PROPORTION, x = droite ? moitie - BORD - ECU : BORD, debut = droite ? MILIEU / 2 : BORD + ECU + ENTRE, place = moitie - BORD - ECU - ENTRE - MILIEU / 2; var cote = droite ? TextAnchor.MiddleRight : TextAnchor.MiddleLeft; c.Ecu = Signe(c.Cadre, "Écu", x, (HAUTEUR - haut) / 2, ECU, haut);
                c.Nom = Pieces.Ecrire(c.Cadre, "Pays", "", debut, 19, place, 28, Pieces.GRAND, Ton.Titre, cote, true); c.Chef = Pieces.Ecrire(c.Cadre, "Chef", "", debut, 48, place, 20, Pieces.CORPS, Ton.Normal, cote);
                (c.Debut, c.Place, c.Droite) = (debut, place, droite); c.EnPersonne = Signe(c.Cadre, "En personne", droite ? debut + place - ROLE : debut, 48, ROLE);
                c.Role = Signe(c.Cadre, "Rôle", droite ? debut + place - ROLE : debut, 74, ROLE); c.Dit = Pieces.Ecrire(c.Cadre, "Ce qu'il est", "", droite ? debut : debut + ROLE + 6, 74, place - ROLE - 6, ROLE, Pieces.CORPS, Ton.Normal, cote); foreach (var t in new[] { c.Nom, c.Chef, c.Dit }) Detacher(t); return c;
            }

            // `icone` : ce qu'il y a entre les deux camps ; `dit` : son mot, nul s'il n'en a pas.
            internal void Ecrire(CampMontre gauche, CampMontre droite, string icone, string dit, Bulle duMilieu)
            {
                Remplir(cotes[0], gauche); Remplir(cotes[1], droite); signe.texture = SocleInterface.Planche(icone); bool seul = string.IsNullOrEmpty(dit); mot.text = dit ?? ""; signe.rectTransform.anchoredPosition = new Vector2(signe.rectTransform.anchoredPosition.x, -(seul ? (HAUTEUR - SIGNE) / 2 : 23)); bulle.contenu = duMilieu;
            }
            static void Remplir(Cote c, CampMontre m)
            {
                var fond = Fond(m.Livree, m.Eteint); fond.a = .92f; c.Lavis.color = fond; c.Ecu.texture = m.Ecu; c.Ecu.color = m.Eteint ? new Color(.62f, .60f, .57f) : Color.white; c.Role.texture = SocleInterface.Planche(m.Signe); Pieces.Couper(c.Nom, m.Nom, c.Place);
                // Sur le champ en personne, le chef porte devant son nom le signe de ce qu'il y risque, puis de ce qu'il y a laissé.
                bool present = m.SigneDuChef != null; c.EnPersonne.enabled = present; if (present) c.EnPersonne.texture = SocleInterface.Planche(m.SigneDuChef); float recul = present ? ROLE + 6 : 0; var r = c.Chef.rectTransform; r.anchoredPosition = new Vector2(c.Droite ? c.Debut : c.Debut + recul, r.anchoredPosition.y); r.sizeDelta = new Vector2(c.Place - recul, r.sizeDelta.y); Pieces.Couper(c.Chef, m.Chef ?? "", c.Place - recul);
                c.Dit.text = m.Dit; c.Dit.color = Pieces.Couleur(m.Ton); c.Bulle.contenu = m.Bulle;
            }
        }

        // Les hommes des deux camps, bout à bout sur une même barre : le trait du milieu dit qui est en nombre.
        internal sealed class BarreDesForces
        {
            internal const float HAUTEUR = 34; const float ICONE = 24, NOMBRE = 74, BORD = 8, BARRE = 16;
            internal readonly RectTransform Cadre; readonly Text gauche, droite; readonly Image pleinGauche, pleinDroite; readonly Infobulle bulle; readonly float longueur;

            internal BarreDesForces(RectTransform parent, float largeur)
            {
                Cadre = SocleInterface.Cadre(parent, "Forces en présence", 0, 0, largeur, HAUTEUR); var surface = Cadre.gameObject.AddComponent<Image>(); surface.color = Color.clear; bulle = Cadre.gameObject.AddComponent<Infobulle>(); float debut = BORD + ICONE + 6; longueur = largeur - 2 * (debut + NOMBRE);
                Signe(Cadre, "Hommes", BORD, (HAUTEUR - ICONE) / 2, ICONE).texture = SocleInterface.Planche("BarreDuPays/hommes"); Signe(Cadre, "Hommes", largeur - BORD - ICONE, (HAUTEUR - ICONE) / 2, ICONE).texture = SocleInterface.Planche("BarreDuPays/hommes");
                gauche = Pieces.Ecrire(Cadre, "À gauche", "", debut, 0, NOMBRE, HAUTEUR, Pieces.GRAND, Ton.Titre); droite = Pieces.Ecrire(Cadre, "À droite", "", largeur - debut - NOMBRE, 0, NOMBRE, HAUTEUR, Pieces.GRAND, Ton.Titre, TextAnchor.MiddleRight);
                var rail = Pieces.Habiller(SocleInterface.Cadre(Cadre, "Rail", debut + NOMBRE, (HAUTEUR - BARRE) / 2, longueur, BARRE), Plaque.Rail).transform; pleinGauche = Pieces.Habiller(SocleInterface.Cadre(rail, "Part de gauche", 1, 1, 0, BARRE - 2), Plaque.Plein); pleinDroite = Pieces.Habiller(SocleInterface.Cadre(rail, "Part de droite", 1, 1, 0, BARRE - 2), Plaque.Plein);
                var milieu = SocleInterface.Cadre(rail, "Milieu", longueur / 2 - 1, -4, 2, BARRE + 8).gameObject.AddComponent<Image>(); milieu.color = SocleInterface.Couleur("titre"); milieu.raycastTarget = false;
            }
            internal void Ecrire(long a, long b, Color teinteA, Color teinteB, Bulle dit)
            {
                gauche.text = TexteDuMonde.Nombre(a); droite.text = TexteDuMonde.Nombre(b); bulle.contenu = dit; pleinGauche.color = teinteA; pleinDroite.color = teinteB; float dedans = longueur - 2, part = a + b > 0 ? Mathf.Round(dedans * a / (a + b)) : dedans / 2;
                pleinGauche.rectTransform.sizeDelta = new Vector2(part, BARRE - 2); pleinDroite.rectTransform.anchoredPosition = new Vector2(1 + part, -1); pleinDroite.rectTransform.sizeDelta = new Vector2(dedans - part, BARRE - 2);
            }
        }

        // Ce que chaque camp compte, une ligne par sorte : le mot au milieu, les nombres à ses côtés, et des barres qui s'en éloignent, toutes à la même échelle.
        internal sealed class LignesEnMiroir
        {
            internal const float LIGNE = 28; const float ICONE = 22, ENTRE = 7, NOMBRE = 58, BARRE = 12, BORD = 8;
            sealed class Rang { internal RectTransform Cadre; internal Image Fond, BarreGauche, BarreDroite; internal RawImage Icone; internal Text Mot, Gauche, Droite; internal Infobulle Bulle; }

            internal readonly RectTransform Cadre; readonly float largeur; readonly List<Rang> rangs = new List<Rang>();
            internal LignesEnMiroir(RectTransform parent, float largeur) { this.largeur = largeur; Cadre = SocleInterface.Cadre(parent, "Camp contre camp", 0, 0, largeur, 0); }

            Rang Prendre(int i)
            {
                while (rangs.Count <= i)
                {
                    var c = SocleInterface.Cadre(Cadre, "Ligne", 0, rangs.Count * LIGNE, largeur, LIGNE); var r = new Rang { Cadre = c, Fond = c.gameObject.AddComponent<Image>(), Bulle = c.gameObject.AddComponent<Infobulle>() }; r.Fond.color = new Color(1, 1, 1, rangs.Count % 2 == 0 ? .022f : 0);
                    r.BarreGauche = Pieces.Habiller(SocleInterface.Cadre(c, "Barre de gauche", 0, 0, 0, BARRE), Plaque.Plein); r.BarreDroite = Pieces.Habiller(SocleInterface.Cadre(c, "Barre de droite", 0, 0, 0, BARRE), Plaque.Plein); r.Icone = Signe(c, "Icône", 0, (LIGNE - ICONE) / 2, ICONE); r.Mot = Pieces.Ecrire(c, "Mot", "", 0, 0, 0, LIGNE);
                    r.Gauche = Pieces.Ecrire(c, "À gauche", "", 0, 0, NOMBRE, LIGNE, Pieces.VALEUR, Ton.Titre, TextAnchor.MiddleRight); r.Droite = Pieces.Ecrire(c, "À droite", "", 0, 0, NOMBRE, LIGNE, Pieces.VALEUR, Ton.Titre); rangs.Add(r);
                }
                return rangs[i];
            }

            // Rend la hauteur prise.
            internal float Ecrire(params LigneDeCamps[] lignes)
            {
                float mots = 0; for (int i = 0; i < lignes.Length; i++) { var r = Prendre(i); var l = lignes[i]; r.Cadre.name = l.Mot; r.Mot.text = l.Mot; r.Icone.texture = SocleInterface.Planche(l.Icone); r.Gauche.text = TexteDuMonde.Nombre(l.Gauche); r.Droite.text = TexteDuMonde.Nombre(l.Droite); r.Bulle.contenu = l.Bulle; mots = Mathf.Max(mots, Mathf.Ceil(r.Mot.preferredWidth)); }
                float centre = ICONE + ENTRE + mots, debut = Mathf.Round((largeur - centre) / 2), course = debut - 2 * ENTRE - 2 - NOMBRE - BORD; long plein = lignes.SelectMany(l => new[] { l.Gauche, l.Droite }).DefaultIfEmpty(0).Max();
                for (int i = 0; i < rangs.Count; i++)
                {
                    var r = rangs[i]; bool sert = i < lignes.Length; if (r.Cadre.gameObject.activeSelf != sert) r.Cadre.gameObject.SetActive(sert); if (!sert) continue; var l = lignes[i]; r.Icone.rectTransform.anchoredPosition = new Vector2(debut, r.Icone.rectTransform.anchoredPosition.y); r.Mot.rectTransform.anchoredPosition = new Vector2(debut + ICONE + ENTRE, 0); r.Mot.rectTransform.sizeDelta = new Vector2(mots, LIGNE);
                    float finGauche = debut - 2 * ENTRE, debutDroite = debut + centre + 2 * ENTRE; r.Gauche.rectTransform.anchoredPosition = new Vector2(finGauche - NOMBRE, 0); r.Droite.rectTransform.anchoredPosition = new Vector2(debutDroite, 0);
                    float g = Longueur(l.Gauche, plein, course), d = Longueur(l.Droite, plein, course), haut = -(LIGNE - BARRE) / 2; r.BarreGauche.rectTransform.anchoredPosition = new Vector2(finGauche - NOMBRE - 2 - g, haut); r.BarreGauche.rectTransform.sizeDelta = new Vector2(g, BARRE); r.BarreDroite.rectTransform.anchoredPosition = new Vector2(debutDroite + NOMBRE + 2, haut); r.BarreDroite.rectTransform.sizeDelta = new Vector2(d, BARRE); r.BarreGauche.color = l.TeinteGauche; r.BarreDroite.color = l.TeinteDroite;
                }
                float h = lignes.Length * LIGNE; Cadre.sizeDelta = new Vector2(largeur, h); return h;
            }
            // Un homme seul se voit encore ; personne ne se dessine pas.
            static float Longueur(long n, long plein, float course) => n <= 0 ? 0 : Mathf.Max(2, Mathf.Round(course * n / plein));
        }
    }
}
