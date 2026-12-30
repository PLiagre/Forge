using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace Forge.Bataille
{
    // Un clic, à gauche ou à droite, et le survol, sur une pièce qui montre une troupe.
    sealed class PieceDeTroupe : MonoBehaviour, IPointerClickHandler, IPointerEnterHandler, IPointerExitHandler
    {
        internal int troupe; internal MainDeBataille main;
        public void OnPointerClick(PointerEventData e) { if (main == null || main.automatique || e.button == PointerEventData.InputButton.Middle) return; var k = Keyboard.current; main.Cliquer(troupe, e.button == PointerEventData.InputButton.Right, k != null && (k.shiftKey.isPressed || k.ctrlKey.isPressed)); }
        public void OnPointerEnter(PointerEventData _) { if (main != null) main.Designee = troupe; }
        public void OnPointerExit(PointerEventData _) => Quitter();
        void OnDisable() => Quitter();
        void Quitter() { if (main != null && main.Designee == troupe) main.Designee = -1; }
    }

    // Au-dessus de chaque troupe, son fanion : la couleur de son camp, son arme, les hommes qui y tiennent encore, son courage. On la prend, ou on l'attaque, en cliquant dessus. De près, dans les
    // rangs, il s'efface ; deux fanions ne se couvrent pas, l'un monte au-dessus de l'autre.
    public sealed class FanionsDeBataille
    {
        const float LARGEUR = 66, HAUTEUR = 26, BANDE = 5, DEDANS = 9, DEHORS = 30, LEVE = 0.35f, ESPACE = 2, SOUPLESSE = 9;
        sealed class Fanion { public RectTransform cadre; public CanvasGroup voile; public Image fond; public RawImage arme; public Text nombre; public JaugeDeBataille courage; public int hommes = -1, plaque = -1; public float ecart; public bool la, deroute; public Vector2 place; }

        readonly RectTransform toile; readonly Fanion[] fanions; readonly ArmeesDeBataille armees; readonly MainDeBataille main;

        public FanionsDeBataille(Transform parent, ArmeesDeBataille armees, MainDeBataille main, IReadOnlyList<Color> couleurs)
        {
            this.armees = armees; this.main = main; toile = Pieces.Couvrir(parent, "Fanions"); toile.gameObject.AddComponent<Canvas>(); toile.gameObject.AddComponent<GraphicRaycaster>(); fanions = armees.Bataille.Troupes.Select(t => Coudre(t, couleurs[t.Camp])).ToArray();
        }

        Fanion Coudre(TroupeDeBataille t, Color couleur)
        {
            var f = new Fanion(); f.cadre = SocleInterface.Cadre(toile, "Fanion " + t.Identifiant, 0, 0, LARGEUR, HAUTEUR); f.cadre.anchorMin = f.cadre.anchorMax = Vector2.zero; f.cadre.pivot = new Vector2(.5f, 0); f.fond = Pieces.Habiller(f.cadre, Plaque.Infobulle, true); f.voile = f.cadre.gameObject.AddComponent<CanvasGroup>();
            var bande = SocleInterface.Cadre(f.cadre, "Camp", 2, 2, BANDE, HAUTEUR - 4).gameObject.AddComponent<Image>(); bande.color = couleur; bande.raycastTarget = false; f.arme = SocleInterface.Icone(f.cadre, MotsDeBataille.SigneDeLArme(t.Arme), BANDE + 4, 2, 18); f.nombre = Pieces.Ecrire(f.cadre, "Hommes", "", BANDE + 24, 1, LARGEUR - BANDE - 28, 19, Pieces.CORPS, Ton.Titre, TextAnchor.MiddleCenter);
            f.courage = new JaugeDeBataille(f.cadre, "Courage", BANDE + 4, HAUTEUR - 6, LARGEUR - BANDE - 7, 4, bord: 0.5f); var p = f.cadre.gameObject.AddComponent<PieceDeTroupe>(); p.troupe = t.Identifiant; p.main = main; f.cadre.gameObject.SetActive(false); return f;
        }

        // Après la caméra : chacun se pose au-dessus de son enseigne. `echelle` : les pixels d'un point de la toile.
        public void Suivre(Camera camera, float echelle, float duree)
        {
            var oeil = camera.transform.position; float suite = 1 - Mathf.Exp(-SOUPLESSE * duree);
            for (int i = 0; i < fanions.Length; i++)
            {
                var f = fanions[i]; var haut = armees.Enseignes.Haut(i) + Vector3.up * LEVE; var ecran = camera.WorldToScreenPoint(haut); float loin = Vector3.Distance(oeil, haut), clair = Mathf.SmoothStep(0, 1, Mathf.InverseLerp(DEDANS, DEHORS, loin)); bool la = main.Presente(i) && ecran.z > 0 && clair > 0.02f && ecran.x > -60 && ecran.y > -40 && ecran.x < camera.pixelWidth + 60 && ecran.y < camera.pixelHeight + 40;
                if (la != f.la) { f.la = la; f.cadre.gameObject.SetActive(la); f.ecart = 0; } if (!la) continue; f.place = new Vector2(ecran.x, ecran.y) / echelle; f.voile.alpha = clair; Ecrire(f, i);
            }
            // Le plus proche garde sa place ; un autre qui le couvrirait passe au-dessus.
            var montres = fanions.Where(f => f.la).ToArray(); for (int i = 0; i < montres.Length; i++)
            {
                var f = montres[i]; float voulu = 0; for (int essai = 0; essai <= i; essai++) { bool libre = true; for (int j = 0; j < i; j++) { var g = montres[j]; if (Mathf.Abs(g.place.x - f.place.x) >= LARGEUR + ESPACE) continue; float bas = g.cadre.anchoredPosition.y, mien = f.place.y + voulu; if (mien < bas + HAUTEUR + ESPACE && mien > bas - HAUTEUR - ESPACE) { voulu = bas + HAUTEUR + ESPACE - f.place.y; libre = false; } } if (libre) break; }
                f.ecart = Mathf.Lerp(f.ecart, voulu, suite); f.cadre.anchoredPosition = new Vector2(Mathf.Round(f.place.x), Mathf.Round(f.place.y + f.ecart));
            }
        }

        void Ecrire(Fanion f, int i)
        {
            int hommes = armees.Hommes.Debout(i); if (f.hommes != hommes) { f.hommes = hommes; f.nombre.text = TexteDuMonde.Nombre(hommes); } var v = armees.Scene.Vues[i]; bool deroute = v.attitude == Attitude.Deroute; if (deroute != f.deroute) { f.deroute = deroute; f.arme.texture = SocleInterface.Planche(deroute ? "Bataille/deroute" : MotsDeBataille.SigneDeLArme(armees.Bataille.Troupes[i].Arme)); f.nombre.color = Pieces.Couleur(deroute ? Ton.Mauvais : Ton.Titre); }
            f.courage.Montrer(1 - v.peur, MotsDeBataille.Courage(1 - v.peur)); int plaque = main.Choisies.Contains(i) ? 2 : main.Survolee == i ? 1 : 0; if (plaque != f.plaque) { f.plaque = plaque; f.fond.sprite = MatieresCabinet.De(plaque == 2 ? Plaque.Choisi : plaque == 1 ? Plaque.Survol : Plaque.Infobulle); }
        }
    }
}
