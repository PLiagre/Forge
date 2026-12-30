using System;
using System.Collections.Generic;
using Forge.Interface;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Bataille
{
    // Un clic, à gauche ou à droite, et le survol, sur le signe d'un ouvrage de la place ou de sa grand-place.
    sealed class PieceDePlace : MonoBehaviour, IPointerClickHandler, IPointerEnterHandler, IPointerExitHandler
    {
        internal OuvrageVise ouvrage; internal float2 ou; internal MainDeBataille main; internal Action<Vector2> mener;
        public void OnPointerClick(PointerEventData e)
        {
            if (main == null || main.automatique || e.button == PointerEventData.InputButton.Middle) return; bool ordonne = e.button == PointerEventData.InputButton.Right || !ouvrage.Rien && main.Attente != null && main.Attente != OrdreDeTroupe.CHARGER;
            if (!ordonne) mener(ou); else if (ouvrage.Rien) main.Aller(ou); else main.Ordonner(ouvrage);
        }
        public void OnPointerEnter(PointerEventData _) { if (main != null) { main.Montre = ouvrage; main.Lieu = ou; } }
        public void OnPointerExit(PointerEventData _) => Quitter();
        void OnDisable() => Quitter();
        void Quitter() { if (main != null && main.Montre == ouvrage) { main.Montre = default; main.Lieu = null; } }
    }

    // Au-dessus de chaque porte, de chaque mur que les pierres entament, de chaque brèche et de la grand-place, un signe : ce qu'il en reste, et si l'on y passe. Un clic y mène la caméra ;
    // à droite, on y envoie ses troupes. De près, il s'efface.
    public sealed class ReperesDeLaPlace
    {
        const float COTE = 32, JAUGE = 4, DEDANS = 14, DEHORS = 40, AU_DESSUS = 1.5f, SUR_LA_PLACE = 7, SUR_LA_BRECHE = 5;
        sealed class Repere { public RectTransform cadre; public CanvasGroup voile; public Image fond; public RawImage signe; public JaugeDeBataille jauge; public OuvrageVise ouvrage; public PieceDePlace piece; public Vector3 ou; public string icone, montree; public bool la, vise; public Color teinte; }

        readonly RectTransform toile; readonly List<Repere> reperes = new List<Repere>(); readonly ArmeesDeBataille armees; readonly MainDeBataille main; readonly DecorDeBataille terrain; readonly Action<Vector2> mener; readonly Repere coeur; readonly float aTenir;
        public readonly List<Rect> Pris = new List<Rect>(); // les signes montrés, en points de la toile
        public static string Nom(OuvrageVise v) => v.Rien ? "La grand-place" : (v.EstUnPan ? "Mur " : "Porte ") + v.Rang;

        public ReperesDeLaPlace(Transform parent, ArmeesDeBataille armees, MainDeBataille main, DecorDeBataille terrain, float aTenir, Action<Vector2> mener)
        {
            this.armees = armees; this.main = main; this.terrain = terrain; this.mener = mener; this.aTenir = aTenir; toile = Pieces.Couvrir(parent, "Repères"); toile.gameObject.AddComponent<Canvas>(); toile.gameObject.AddComponent<GraphicRaycaster>();
            var place = main.Murs.Place; for (int k = 0; k < place.Portes.Length; k++) if (place.Portes[k] != null) Coudre(OuvrageVise.Porte(k), place.Portes[k].Milieu); for (int k = 0; k < place.Pans.Length; k++) if (place.Pans[k] != null) Coudre(OuvrageVise.Pan(k), place.Pans[k].Milieu); coeur = Coudre(default, place.Lue.Coeur);
        }

        Repere Coudre(OuvrageVise v, float2 ou)
        {
            var r = new Repere { ouvrage = v }; r.cadre = SocleInterface.Cadre(toile, Nom(v), 0, 0, COTE, COTE); r.cadre.anchorMin = r.cadre.anchorMax = Vector2.zero; r.cadre.pivot = new Vector2(.5f, 0); r.fond = Pieces.Habiller(r.cadre, Plaque.Infobulle, true); r.voile = r.cadre.gameObject.AddComponent<CanvasGroup>();
            r.icone = v.Rien ? "Cabinet/ville" : v.EstUnePorte ? "Bataille/porte" : "Cabinet/murs"; r.signe = SocleInterface.Icone(r.cadre, r.icone, 5, 3, 22); r.jauge = new JaugeDeBataille(r.cadre, "Solidité", 4, COTE - 7, COTE - 8, JAUGE, bord: 0.5f); r.jauge.Cadre.gameObject.SetActive(false);
            r.piece = r.cadre.gameObject.AddComponent<PieceDePlace>(); r.piece.ouvrage = v; r.piece.main = main; r.piece.ou = ou; r.piece.mener = mener; r.cadre.gameObject.AddComponent<Infobulle>().lire = () => Dire(v); float2 p = ou; float sol = terrain.Hauteur(p.x, p.y);
            r.ou = new Vector3(p.x, v.Rien ? sol + SUR_LA_PLACE : v.EstUnePorte ? terrain.Faite(p.x, p.y) + AU_DESSUS : Crete(v.Rang), p.y); r.cadre.gameObject.SetActive(false); reperes.Add(r); return r;
        }
        float Crete(int pan) { var p = main.Murs.Place.Pans[pan]; return p.Chemin(p.Longueur / 2) + (p.hourde ? 4.5f : 3.2f); }

        EtatDePlace Etat { get { var f = armees.Film; return f.Pas(f.Temps >= f.Fin ? f.Dernier : f.Intervalle).Place; } }
        Bulle Dire(OuvrageVise v)
        {
            if (!v.Rien) return main.Murs.Fiche(v, armees.Scene, main.Choisies.Count > 0 && main.Mene()); float tenu = Etat.CoeurTenuS; var b = new Bulle(Nom(v), "L'assaillant qui la tient prend la ville.").Ligne("À tenir", Secondes(aTenir)); return tenu > 0 ? b.Ligne("Tenue", Secondes(tenu), main.Murs.Assaille ? Ton.Bon : Ton.Mauvais) : b;
        }
        static string Secondes(float s) => TexteDuMonde.Nombre((long)math.round(s)) + " s";

        // Après la caméra : chacun à sa place, au-dessus de ce qu'il nomme. `echelle` : les pixels d'un point de la toile.
        public void Suivre(Camera camera, float echelle)
        {
            var etat = Etat; var oeil = camera.transform.position; Pris.Clear(); foreach (var r in reperes)
            {
                float reste = r.ouvrage.Rien ? 1 : MainSurLaPlace.Reste(etat, r.ouvrage); bool passe = MainSurLaPlace.Passe(etat, r.ouvrage); if (r.ouvrage.EstUnPan && reste >= 1) { Montrer(r, false); continue; }
                var ou = r.ou; if (r.ouvrage.EstUnPan && passe) ou.y = terrain.Hauteur(ou.x, ou.z) + SUR_LA_BRECHE; var ecran = camera.WorldToScreenPoint(ou); float clair = math.smoothstep(DEDANS, DEHORS, Vector3.Distance(oeil, ou)); bool la = ecran.z > 0 && clair > 0.02f && ecran.x > -30 && ecran.y > -40 && ecran.x < camera.pixelWidth + 30 && ecran.y < camera.pixelHeight + 10;
                Montrer(r, la); if (!la) continue; r.voile.alpha = clair; var pied = r.cadre.anchoredPosition = new Vector2(math.round(ecran.x / echelle), math.round(ecran.y / echelle)); Pris.Add(new Rect(pied.x - COTE / 2, pied.y, COTE, COTE)); Ecrire(r, reste, passe);
            }
        }
        static void Montrer(Repere r, bool la) { if (r.la == la) return; r.la = la; r.cadre.gameObject.SetActive(la); }

        void Ecrire(Repere r, float reste, bool passe)
        {
            string icone = r.ouvrage.EstUnPan && passe ? "Bataille/breche" : r.icone; if (icone != r.montree) { r.montree = icone; r.signe.texture = SocleInterface.Planche(icone); }
            // Ce par où l'on passe porte la couleur de qui en profite.
            var teinte = passe ? Pieces.Couleur(main.Murs.Assaille ? Ton.Bon : Ton.Mauvais) : Pieces.Couleur(Ton.Titre); if (r.ouvrage.Rien) teinte = Pieces.Couleur(Ton.Titre); if (teinte != r.teinte) { r.teinte = teinte; r.signe.color = teinte; }
            float tenue = r == coeur ? Etat.CoeurTenuS / math.max(1, aTenir) : 0; bool mesure = r == coeur ? tenue > 0 : !passe && reste < 1; if (r.jauge.Cadre.gameObject.activeSelf != mesure) r.jauge.Cadre.gameObject.SetActive(mesure); if (mesure) { if (r == coeur) r.jauge.Montrer(tenue, SocleInterface.Couleur(main.Murs.Assaille ? "mousse" : "braise")); else r.jauge.Montrer(reste, MotsDeBataille.Courage(reste)); }
            bool vise = main.Vise == r.ouvrage && !r.ouvrage.Rien; if (vise != r.vise) { r.vise = vise; r.fond.sprite = MatieresCabinet.De(vise ? Plaque.Survol : Plaque.Infobulle); }
        }
    }

    // Sous le rapport des forces, tant que l'assaillant tient la grand-place : qui la tient, et ce qu'il lui manque pour prendre la ville.
    public sealed class TenueDeLaPlace
    {
        public const string NOM = "La grand-place"; const float LARGEUR = 300, HAUTEUR = 34;
        public readonly RectTransform Cadre; readonly JaugeDeBataille jauge; readonly float aTenir; readonly Color couleur;

        // `assaille` : le joueur est l'assaillant ; nul, il ne fait que regarder.
        public TenueDeLaPlace(Transform toile, bool? assaille, float aTenir)
        {
            this.aTenir = math.max(1, aTenir); Cadre = Pieces.Ancrer(SocleInterface.Cadre(toile, NOM, 0, 0, LARGEUR, HAUTEUR), Pieces.HAUT_MILIEU, 0, BalanceDesForces.HAUTEUR + 6); Pieces.Habiller(Cadre, Plaque.Infobulle); SocleInterface.Icone(Cadre, "Cabinet/ville", 10, 4, 20); var ton = assaille == null ? Ton.Attention : assaille.Value ? Ton.Bon : Ton.Mauvais;
            Pieces.Ecrire(Cadre, "Qui la tient", assaille == null ? "Les assaillants tiennent la grand-place" : assaille.Value ? "Vous tenez la grand-place" : "L'ennemi tient la grand-place", 38, 0, LARGEUR - 46, HAUTEUR - 8, Pieces.CORPS, ton); couleur = Pieces.Couleur(ton); jauge = new JaugeDeBataille(Cadre, "Tenue", 8, HAUTEUR - 9, LARGEUR - 16, 5); Cadre.gameObject.SetActive(false);
        }
        // `tenu` : depuis combien de secondes de bataille, tel que le monde le compte.
        public void Afficher(float tenu) { bool la = tenu > 0; if (Cadre.gameObject.activeSelf != la) Cadre.gameObject.SetActive(la); if (la) jauge.Montrer(tenu / aTenir, couleur); }
    }
}
