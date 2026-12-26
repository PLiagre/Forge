using System;
using System.Collections.Generic;
using System.Globalization;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    public sealed class OutilRue : MonoBehaviour
    {
        DossierBourg dossier;
        DessinBourg dessin;
        Text legende, message;
        Transform commandes;
        InputField largeur, foyers;
        Button ouvrir, preparer, confirmer, annuler;
        readonly List<Vector2> points = new List<Vector2>();
        public OrdreConfirme Ordre { get; private set; }
        bool edition;
        long cible;
        string maisonCible, erreur;
        string Maison => dossier.GetComponent<CabinetDeCarte>().Partie.Maison?.Presente == true
            ? dossier.GetComponent<CabinetDeCarte>().Partie.Maison.Donnees.Id : null;
        // Le droit de tracer : la province montrée est celle du plan, et le monde dit son bourg au joueur.
        bool Permis() { var p = dossier.GetComponent<PanneauDeProvince>().Montree; return p != null && p.CellId == dossier.Cellule && p.Tenue == TenueDuBourg.Vous && p.Maison == Maison; }
        bool MemeContexte() => Permis() && cible == dossier.Cellule && maisonCible == Maison;
        public void Initialiser(DossierBourg dossier, DessinBourg dessin, Text legende, int port)
        {
            this.dossier = dossier; this.dessin = dessin; this.legende = legende; Ordre = OrdreConfirme.Local(port);
            ouvrir = Bouton(transform, "Tracer une rue", 650, 20, 320, () =>
            {
                if (!Permis()) return;
                cible = dossier.Cellule; maisonCible = Maison; erreur = null; Mode(true);
            }, "Commence le tracé d'une rue sur le plan, sur vos terres seulement.");
            commandes = new GameObject("Préparer une rue", typeof(RectTransform)).transform; commandes.SetParent(transform, false);
            var cadre = (RectTransform)commandes; cadre.anchorMin = cadre.anchorMax = cadre.pivot = new Vector2(0, 1);
            cadre.anchoredPosition = new Vector2(24, -528);
            largeur = Saisie("Largeur (m)", 0, "6"); foyers = Saisie("Foyers", 310, "1");
            preparer = Bouton(commandes, "Relire le tracé", 650, 0, 240, Preparer, "Prépare la rue tracée, sans l'envoyer ; le monde en calculera le coût.");
            annuler = Bouton(commandes, "Annuler / Retour", 926, 0, 264, () =>
            { if (Ordre.Recommencer()) { points.Clear(); erreur = null; Mode(false); } }, "Abandonne le tracé et revient au plan ; rien n'est envoyé.");
            message = SocleInterface.Texte(commandes, "", 0, 56, 1190);
            confirmer = Bouton(commandes, "Confirmer la rue", 650, 116, 240, () => { if (MemeContexte()) _ = Ordre.Confirmer(); }, "Envoie la rue au monde ; il l'applique au jour suivant.");
            MatieresCabinet.Engagement(confirmer);
            dessin.Pointer = p =>
            {
                if (!edition || !MemeContexte() || Ordre.Brouillon != null || Ordre.EnCours || Ordre.Recu != null) return;
                points.Add(p); erreur = null; dessin.Esquisser(points.ToArray());
            };
            Mode(false);
        }
        InputField Saisie(string titre, float x, string valeur)
        {
            SocleInterface.Texte(commandes, titre, x, 12, 130);
            var champ = new GameObject(titre, typeof(RectTransform), typeof(Image), typeof(InputField)).GetComponent<RectTransform>();
            champ.SetParent(commandes, false); champ.anchorMin = champ.anchorMax = champ.pivot = new Vector2(0, 1);
            champ.anchoredPosition = new Vector2(x + 140, 0); champ.sizeDelta = new Vector2(130, 44);
            var saisie = champ.GetComponent<InputField>(); saisie.characterLimit = 12;
            saisie.textComponent = SocleInterface.Texte(champ, "", 8, 10, 114); saisie.text = valeur;
            return saisie;
        }
        static Button Bouton(Transform parent, string nom, float x, float y, float largeur, Action action, string phrase)
        {
            var bouton = SocleInterface.Commande(parent, nom, x, y, action, phrase: phrase);
            bouton.GetComponent<RectTransform>().sizeDelta = new Vector2(largeur, 44);
            bouton.GetComponentInChildren<Text>().rectTransform.sizeDelta = new Vector2(largeur, 44);
            return bouton;
        }
        void Mode(bool actif)
        {
            edition = actif; commandes.gameObject.SetActive(actif); legende.gameObject.SetActive(!actif);
            ouvrir.gameObject.SetActive(!actif); dessin.raycastTarget = actif;
            dessin.rectTransform.sizeDelta = new Vector2(1190, actif ? 360 : 510);
            if (!actif) dessin.Esquisser(Array.Empty<Vector2>());
        }
        void Preparer()
        {
            if (!MemeContexte()) return;
            try
            {
                Ordre.Preparer(OrdreRue.Creer(maisonCible, cible, points.ToArray(), largeur.text, foyers.text),
                    Resume(dossier.Bourg(cible), points.Count, largeur.text, foyers.text));
                erreur = null;
            }
            catch (Exception e) { erreur = TexteDuMonde.Absence(e.Message, cible.ToString(CultureInfo.InvariantCulture)); }
        }
        void LateUpdate()
        {
            if (Ordre == null) return;
            ouvrir.interactable = Permis();
            if (!edition) return;
            bool contexte = MemeContexte();
            if (!contexte && !Ordre.EnCours && Ordre.Recu == null)
            { Ordre.Annuler(); points.Clear(); Mode(false); return; }
            bool modifiable = contexte && Ordre.Brouillon == null && !Ordre.EnCours && Ordre.Recu == null;
            largeur.interactable = foyers.interactable = modifiable;
            preparer.interactable = modifiable && points.Count >= 2;
            annuler.interactable = !Ordre.EnCours;
            confirmer.gameObject.SetActive(Ordre.Brouillon != null);
            confirmer.interactable = contexte && !Ordre.EnCours && Ordre.Recu == null;
            var recu = Ordre.Recu;
            message.text = recu != null ? Message(recu, dossier.Bourg(cible), cible)
                : Ordre.EnCours ? "Envoi du tracé en cours…" : erreur ?? Ordre.Resume ?? "Cliquez sur le plan pour placer les points : " + points.Count + ". Les pointillés sont votre brouillon. Relisez avant de confirmer.";
        }
        public static string Resume(string bourg, int points, string largeur, string foyers) =>
            "Pointillés : tracé préparé · " + bourg + " · " + points + " points · largeur " + largeur + " m · Foyers : " + foyers + ". Coût calculé par le monde.";
        public static string Message(RecuIntention recu, string bourg, long cellule)
        {
            string c = cellule.ToString(CultureInfo.InvariantCulture);
            if (!recu.Presente) return "Reçu inconnu : " + TexteDuMonde.Absence(recu.Absence, c) + ". Vérifiez le plan avant toute nouvelle demande.";
            return recu.Acceptee ? "Rue reçue pour " + bourg + ", appliquée au jour suivant. Relisez le plan ; ce reçu ne signifie pas chantier terminé." : "Rue refusée : " + TexteDuMonde.Absence(recu.Erreur, c);
        }
        void OnDisable()
        {
            if (Ordre == null || Ordre.EnCours || Ordre.Recu != null) return;
            Ordre.Annuler(); points.Clear(); Mode(false);
        }
    }
}
