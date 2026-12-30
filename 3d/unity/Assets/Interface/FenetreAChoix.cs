using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // La petite fenêtre du milieu : une décision à la fois, avec ce qu'elle change écrit à côté de chaque réponse. Ce que le monde demande de trancher (un événement, une paix, un
    // appel, une guerre), et les ordres qui engagent. Elle suit le monde tant qu'elle est ouverte, et se ferme seule quand la question ne se pose plus.
    public sealed class FenetreAChoix
    {
        public const string NOM = "Décision", PLUS_TARD = "Plus tard"; public const float LARGEUR = 460;
        const float MARGE = 12, PAGE = LARGEUR - 2 * MARGE;

        public readonly RectTransform Cadre; readonly Feuille feuille; readonly Text titre; readonly RawImage icone; readonly EtatDuPays e; readonly DessinServi dessin; Func<Feuille, bool> ecrire; Geste principal; int version = -1;

        // Ce qui est ouvert ; nul, rien ne l'est.
        public string Cle { get; private set; } public bool Ouverte => Cle != null;

        public FenetreAChoix(Transform toile, EtatDuPays etat, MainDuJoueur main)
        {
            e = etat; dessin = new DessinServi(etat, main); Cadre = Pieces.Panneau(toile, NOM, Pieces.CENTRE, 0, 60, LARGEUR, 200); var tete = Pieces.Entete(Cadre, "AlertesEtOrdres/evenement", "", Fermer, "Ferme sans rien décider."); titre = tete.titre; icone = tete.icone;
            feuille = new Feuille(SocleInterface.Cadre(Cadre, "Page", MARGE, Pieces.ENTETE + 4, PAGE, 0), PAGE); Cadre.gameObject.SetActive(false);
        }

        void Montrer(string cle, string nom, string signe, Func<Feuille, bool> page, Geste valide = null) { Cle = cle; ecrire = page; principal = valide; icone.texture = SocleInterface.Planche(signe); Pieces.Couper(titre, nom, LARGEUR - 96); Cadre.SetAsLastSibling(); Cadre.gameObject.SetActive(true); Ecrire(); }
        public void Fermer() { Cle = null; ecrire = null; principal = null; Cadre.gameObject.SetActive(false); }
        // La touche Entrée : le geste d'une confirmation. Une décision du pays se tranche à la souris, pour qu'aucune touche ne décide par mégarde. Fermée, elle laisse la touche à
        // la fenêtre de derrière.
        public Func<bool> Derriere = () => false;
        public bool Valider() { if (!Ouverte) return Derriere(); var g = principal; if (g == null || g.Refus != null) return false; Fermer(); g.Agir(); return true; }

        // À chaque image.
        public void Afficher() { if (Ouverte && version != e.Version) Ecrire(); }
        void Ecrire() { version = e.Version; feuille.Commencer(); if (!ecrire(feuille)) { Fermer(); return; } Cadre.sizeDelta = new Vector2(LARGEUR, Pieces.ENTETE + 4 + feuille.Finir(8)); }

        // Un ordre à confirmer : ce qu'il change, puis ses gestes ; chacun ferme la fenêtre.
        public void Demander(Demande d)
        {
            var gestes = d.Gestes.Select(g => new Geste(g.Nom, g.Icone, () => { Fermer(); g.Agir(); }, g.Bulle).Avec(g.Libelle).Si(g.Refus).Grave(g.Engage)).ToArray();
            Montrer(d.Cle, d.Titre, d.Icone, f => { if (d.Texte != null) f.Note(d.Texte, Ton.Normal); if (d.Detail != null) foreach (var (libelle, valeur, ton) in d.Detail.Lignes) f.Ligne(null, libelle, valeur ?? "", ton); f.Gestes(gestes); return true; }, d.Gestes[0]);
        }

        // Une décision du pays, telle que le monde l'écrit : ce qui arrive, ce que cela change, ce qui reste pour répondre et ce qui se fait sans réponse, puis chaque réponse avec ce
        // qu'elle coûte et ce qu'elle rapporte.
        public void Decider(string cle)
        {
            if (!(e.Decisions?.De(cle) is DecisionServie ouverte)) return; Montrer(cle, ouverte.Titre, ouverte.Icone, f =>
            {
                // Une lecture qui manque ne referme rien : la question tient tant que le monde n'a pas dit qu'elle ne se pose plus.
                if (e.Decisions == null) { f.Note(MotsDuPays.EN_LECTURE); return true; } if (!(e.Decisions.De(cle) is DecisionServie d)) return false; f.Note(d.Dit, Ton.Normal); dessin.Rangees(f, d.Rangees);
                f.Ligne("AlertesEtOrdres/sablier", "Pour décider", TexteDuMonde.Jours(d.Jours), Ton.Attention, d.Sinon == null ? null : new Bulle("Passé ce délai", MotsDuPays.Phrase(d.Sinon))); f.Section("Décider"); foreach (var c in d.Choix) dessin.Reponse(f, c, Fermer);
                f.Gestes(new Geste(PLUS_TARD, "AlertesEtOrdres/sablier", Fermer, "Elle attend parmi les alertes et sur la frise de l'année.").Avec(PLUS_TARD)); return true;
            });
        }
    }
}
