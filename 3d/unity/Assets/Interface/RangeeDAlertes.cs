using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Un clic sur un fanion : le gauche mène au cas, le droit range l'alerte.
    sealed class ClicDeFanion : MonoBehaviour, IPointerClickHandler
    {
        internal Action gauche, droit;
        public void OnPointerClick(PointerEventData e) { if (e.button == PointerEventData.InputButton.Left) gauche?.Invoke(); else if (e.button == PointerEventData.InputButton.Right) droit?.Invoke(); }
    }

    // Les alertes du monde, en fanions sous le bandeau, de la plus grave à la moins grave : une icône par sorte, sa couleur par gravité, son compte quand elle
    // a plusieurs cas. Un clic mène au premier cas, puis au suivant ; un clic droit range l'alerte jusqu'à ce qu'un cas neuf la rappelle. Le survol
    // dit chaque cas : où, et combien. Une cause neuve se dit aussi quelques secondes sous la rangée, comme le reçu d'un ordre.
    public sealed class RangeeDAlertes
    {
        public const string NOM = "Alertes", ANNONCE = "Annonce";
        public const float Y = 50, PAS = 50, DUREE_S = 6;
        // Au-delà, seules les plus graves se montrent.
        public const int AU_PLUS = 20; const float LARGEUR_DE_L_ANNONCE = 420, ECART = 8, TEXTE_DE_L_ANNONCE = 46;

        sealed class Fanion { public RectTransform Cadre; public Image Fond; public RawImage Icone; public Image Pastille; public Text Compte; public Infobulle Bulle; public ClicDeFanion Clic; }

        public readonly RectTransform Cadre; readonly RectTransform toile; readonly EtatDuPays etat; readonly MainDuJoueur main; readonly Action<AlerteLue, CasDAlerte> ouvrir; readonly List<Fanion> fanions = new List<Fanion>();
        readonly RectTransform annonce; readonly RawImage iconeDeLAnnonce; readonly Text titreDeLAnnonce, detailDeLAnnonce; readonly Button clicDeLAnnonce; readonly Infobulle bulleDeLAnnonce;
        readonly HashSet<string> vues = new HashSet<string>(), rangees = new HashSet<string>(); readonly Dictionary<string, int> prochain = new Dictionary<string, int>(); readonly Queue<(string icone, string titre, string detail, Ton ton, Action clic)> file = new Queue<(string, string, string, Ton, Action)>();
        float large = -1, place = float.PositiveInfinity; int version = -1, recu; double fin; string maison; bool premiere = true;

        public IReadOnlyList<AlerteLue> Montrees { get; private set; } = new AlerteLue[0];
        public string AnnonceEcrite => annonce.gameObject.activeSelf ? titreDeLAnnonce.text : null; public RectTransform Annonce => annonce;

        // `ouvrir` : ce que fait un clic sur un cas (l'événement s'ouvre, le siège se montre) ; la terre du cas est déjà au centre de la carte.
        public RangeeDAlertes(Transform toile, EtatDuPays etat, MainDuJoueur main, Action<AlerteLue, CasDAlerte> ouvrir)
        {
            this.toile = (RectTransform)toile; this.etat = etat; this.main = main; this.ouvrir = ouvrir; Cadre = Pieces.Ancrer(SocleInterface.Cadre(toile, NOM, 0, 0, 0, 48), Pieces.HAUT_MILIEU, 0, Y);
            annonce = Pieces.Panneau(toile, ANNONCE, Pieces.HAUT_MILIEU, 0, 106, 420, 46); var surface = annonce.gameObject.AddComponent<Image>(); surface.color = Color.clear; clicDeLAnnonce = annonce.gameObject.AddComponent<Button>(); clicDeLAnnonce.transition = Selectable.Transition.None; clicDeLAnnonce.navigation = new Navigation { mode = Navigation.Mode.None }; clicDeLAnnonce.interactable = false; bulleDeLAnnonce = annonce.gameObject.AddComponent<Infobulle>();
            iconeDeLAnnonce = SocleInterface.Cadre(annonce, "Icône", 10, 10, 26, 26).gameObject.AddComponent<RawImage>(); iconeDeLAnnonce.raycastTarget = false; titreDeLAnnonce = Pieces.Ecrire(annonce, "Titre", "", 46, 5, 364, 20, Pieces.CORPS, Ton.Titre); detailDeLAnnonce = Pieces.Ecrire(annonce, "Détail", "", 46, 24, 364, 17, Pieces.PETIT, Ton.Sourd);
            annonce.gameObject.SetActive(false);
        }

        // À chaque image.
        public void Afficher(double maintenant)
        {
            if (toile.rect.width != large) { Placer(); Montrer(Montrees); } if (version != etat.Version) { version = etat.Version; Relire(); }
            if (main.Depot != null && recu != main.Depot.Numero) { recu = main.Depot.Numero; file.Clear(); fin = 0; Annoncer(main.Depot.Ton == Ton.Mauvais ? "Cabinet/croix" : "AlertesEtOrdres/coche", main.Depot.Dit, null, main.Depot.Ton, null); }
            if (maintenant < fin) return; if (file.Count == 0) { if (annonce.gameObject.activeSelf) annonce.gameObject.SetActive(false); return; }
            var (icone, titre, detail, ton, clic) = file.Dequeue(); fin = maintenant + DUREE_S; iconeDeLAnnonce.texture = SocleInterface.Planche(icone); bool seul = string.IsNullOrEmpty(detail); titreDeLAnnonce.color = Pieces.Couleur(ton == Ton.Normal ? Ton.Titre : ton);
            titreDeLAnnonce.rectTransform.anchoredPosition = new Vector2(46, seul ? -13 : -5); Pieces.Couper(titreDeLAnnonce, titre, annonce.sizeDelta.x - 56); detailDeLAnnonce.text = ""; if (!seul) Pieces.Couper(detailDeLAnnonce, detail, annonce.sizeDelta.x - 56); clicDeLAnnonce.onClick.RemoveAllListeners(); clicDeLAnnonce.interactable = clic != null; bulleDeLAnnonce.contenu = clic == null ? null : new Bulle(titre, detail); if (clic != null) clicDeLAnnonce.onClick.AddListener(() => clic()); annonce.gameObject.SetActive(true);
        }

        public void Annoncer(string icone, string titre, string detail, Ton ton, Action clic) => file.Enqueue((icone, titre, detail, ton, clic));

        void Relire()
        {
            if (maison != etat.Maison) { maison = etat.Maison; vues.Clear(); rangees.Clear(); prochain.Clear(); file.Clear(); fin = 0; premiere = true; }
            var alertes = etat.Alertes; if (alertes == null) { if (etat.Maison == null) Montrer(new List<AlerteLue>()); return; }
            var cles = new HashSet<string>(alertes.Alertes.SelectMany(a => a.Cas).Select(c => c.Cle));
            // Un cas neuf rappelle une alerte rangée et s'annonce ; ceux qu'on trouve en ouvrant la partie se lisent à leurs fanions.
            foreach (var a in alertes.Alertes)
            {
                var neufs = a.Cas.Where(c => !vues.Contains(c.Cle)).ToList(); if (neufs.Count == 0) continue; rangees.Remove(a.Sorte); if (premiere) continue; var cas = neufs[0]; var alerte = a;
                Annoncer(MotsDuPays.IconeDAlerte(a.Sorte), a.Nom + (neufs.Count > 1 ? " · " + TexteDuMonde.Nombre(neufs.Count) + " lieux" : ""), cas.Dit, MotsDuPays.TonDe(a.Gravite), () => Mener(alerte, cas));
            }
            premiere = false; vues.IntersectWith(cles); vues.UnionWith(cles); rangees.IntersectWith(alertes.Alertes.Select(a => a.Sorte)); Montrer(alertes.Alertes.Where(a => !rangees.Contains(a.Sorte)).Take(AU_PLUS).ToList());
        }

        // La rangée et l'annonce se centrent entre le volet et le bloc du temps.
        void Placer()
        {
            large = toile.rect.width; float gauche = Volet.X + Volet.LARGEUR + ECART, droite = large - BlocDuTemps.LARGEUR - ECART, milieu = (gauche + droite) / 2 - large / 2; place = Mathf.Max(LARGEUR_DE_L_ANNONCE / 2, droite - gauche);
            Cadre.anchoredPosition = new Vector2(milieu, Cadre.anchoredPosition.y); annonce.anchoredPosition = new Vector2(milieu, annonce.anchoredPosition.y); annonce.sizeDelta = new Vector2(Mathf.Min(LARGEUR_DE_L_ANNONCE, place), annonce.sizeDelta.y);
        }

        // Les fanions se serrent s'ils ne tiennent pas dans leur place.
        void Montrer(IReadOnlyList<AlerteLue> montrees)
        {
            Montrees = montrees; float fanion = MatieresCabinet.FANION.x, pas = montrees.Count < 2 ? PAS : Mathf.Min(PAS, (place - fanion) / (montrees.Count - 1)); Cadre.sizeDelta = new Vector2(Mathf.Max(0, (montrees.Count - 1) * pas + fanion), 48);
            for (int i = 0; i < montrees.Count; i++)
            {
                var a = montrees[i]; var f = Prendre(i); f.Cadre.name = a.Nom; f.Cadre.anchoredPosition = new Vector2(i * pas, 0); f.Fond.sprite = MatieresCabinet.De(MotsDuPays.Fanion(a.Gravite)); f.Icone.texture = SocleInterface.Planche(MotsDuPays.IconeDAlerte(a.Sorte));
                f.Pastille.gameObject.SetActive(a.Nombre > 1); f.Compte.text = a.Nombre > 99 ? "99" : TexteDuMonde.Nombre(a.Nombre); f.Bulle.contenu = Dire(a); f.Clic.gauche = () => Suivre(a); f.Clic.droit = () => { rangees.Add(a.Sorte); Montrer(Montrees.Where(x => x.Sorte != a.Sorte).ToList()); };
            }
            for (int i = montrees.Count; i < fanions.Count; i++) fanions[i].Cadre.gameObject.SetActive(false);
        }

        Fanion Prendre(int i)
        {
            while (fanions.Count <= i)
            {
                var cadre = SocleInterface.Cadre(Cadre, "Fanion", 0, 0, MatieresCabinet.FANION.x, MatieresCabinet.FANION.y); var f = new Fanion { Cadre = cadre, Fond = Pieces.Habiller(cadre, Plaque.FanionInformation, true) }; f.Fond.type = Image.Type.Simple; var icone = SocleInterface.Cadre(cadre, "Icône", 7, 5, 30, 30).gameObject.AddComponent<RawImage>(); icone.raycastTarget = false; f.Icone = icone;
                f.Pastille = Pieces.Habiller(SocleInterface.Cadre(cadre, "Compte", 29, 31, 18, 18), Plaque.Pastille); f.Pastille.type = Image.Type.Simple; f.Pastille.color = SocleInterface.Couleur("creux"); f.Compte = Pieces.Ecrire(f.Pastille.transform, "Nombre", "", 0, 0, 18, 18, 11, Ton.Titre, TextAnchor.MiddleCenter);
                f.Bulle = cadre.gameObject.AddComponent<Infobulle>(); f.Clic = cadre.gameObject.AddComponent<ClicDeFanion>(); fanions.Add(f);
            }
            fanions[i].Cadre.gameObject.SetActive(true); return fanions[i];
        }

        // Une alerte en entier : ses cas, où, et combien ; ceux que le monde ne détaille pas se comptent.
        public static Bulle Dire(AlerteLue a)
        {
            var b = a.Nombre == 1 ? new Bulle(a.Nom, a.Cas[0].Dit + ".") : new Bulle(a.Nom); var ton = MotsDuPays.TonDe(a.Gravite);
            if (a.Nombre > 1) { foreach (var c in a.Cas) b.Ligne(c.Lieu, c.Mesure, ton); if (a.Nombre > a.Cas.Count) b.Ligne("Et " + TexteDuMonde.Nombre(a.Nombre - a.Cas.Count) + " autres", null, Ton.Sourd); } return b;
        }

        void Suivre(AlerteLue a) { int i = prochain.TryGetValue(a.Sorte, out int n) ? n % a.Cas.Count : 0; prochain[a.Sorte] = i + 1; Mener(a, a.Cas[i]); }
        void Mener(AlerteLue a, CasDAlerte c) { if (c.CellId is long cellule) main.Voir?.Invoke(cellule); ouvrir?.Invoke(a, c); }
    }
}
