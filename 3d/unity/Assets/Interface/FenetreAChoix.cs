using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // La petite fenêtre du milieu : une décision à la fois, avec ce qu'elle change écrit à côté de chaque réponse. Un événement à trancher, une paix reçue, un ordre
    // qui engage. Elle suit le monde tant qu'elle est ouverte, et se ferme seule quand la question ne se pose plus.
    public sealed class FenetreAChoix
    {
        public const string NOM = "Décision", ACCEPTER = "Accepter la paix", REFUSER = "Refuser la paix", PLUS_TARD = "Plus tard"; public const float LARGEUR = 460;
        const float MARGE = 12, PAGE = LARGEUR - 2 * MARGE;

        public readonly RectTransform Cadre; readonly Feuille feuille; readonly Text titre; readonly RawImage icone; readonly EtatDuPays e; readonly MainDuJoueur m; Func<Feuille, bool> ecrire; Geste principal; int version = -1;

        // Ce qui est ouvert ; nul, rien ne l'est.
        public string Cle { get; private set; } public bool Ouverte => Cle != null;

        public FenetreAChoix(Transform toile, EtatDuPays etat, MainDuJoueur main)
        {
            e = etat; m = main; Cadre = Pieces.Panneau(toile, NOM, Pieces.CENTRE, 0, 60, LARGEUR, 200); var tete = Pieces.Entete(Cadre, "AlertesEtOrdres/evenement", "", Fermer, "Ferme sans rien décider."); titre = tete.titre; icone = tete.icone;
            feuille = new Feuille(SocleInterface.Cadre(Cadre, "Page", MARGE, Pieces.ENTETE + 4, PAGE, 0), PAGE); Cadre.gameObject.SetActive(false);
        }

        void Montrer(string cle, string nom, string signe, Func<Feuille, bool> page, Geste valide = null) { Cle = cle; ecrire = page; principal = valide; icone.texture = SocleInterface.Planche(signe); Pieces.Couper(titre, nom, LARGEUR - 96); Cadre.SetAsLastSibling(); Cadre.gameObject.SetActive(true); Ecrire(); }
        public void Fermer() { Cle = null; ecrire = null; principal = null; Cadre.gameObject.SetActive(false); }
        // La touche Entrée : le geste d'une confirmation. Un événement et une paix se tranchent à la souris, pour qu'aucune touche ne décide par mégarde. Fermée, elle laisse la touche à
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

        // L'événement que le pays doit trancher : ce qui arrive, où, combien de jours restent, et les réponses, chacune avec ce qu'elle coûte et ce qu'elle rapporte.
        public void Trancher(EvenementOuvert ouvert)
        {
            string cle = ouvert.Cle; Montrer(cle, ouvert.Nom, "AlertesEtOrdres/evenement", f =>
            {
                var x = e.Evenement; if (x == null || x.Cle != cle) return false; f.Note(MotsDuPays.Phrase(x.Dit), Ton.Normal); foreach (var l in x.Lieux) { var ici = l; string lieu = e.NomDuLieu(l.CellId, l.Rang); f.Ligne("Cabinet/bourg", lieu, "", Ton.Normal, m.Voir == null ? null : new Bulle(lieu, "Y mène la carte."), m.Voir == null ? (Action)null : () => m.Voir(ici.CellId)); }
                var defaut = x.Choix.FirstOrDefault(c => c.Id == x.ParDefaut); f.Ligne("AlertesEtOrdres/sablier", "Pour décider", TexteDuMonde.Jours(Math.Max(0, x.FermeAuTick - e.Tick)), Ton.Attention, defaut == null ? null : new Bulle("Passé ce délai", defaut.Nom + ".")); f.Section("Décider"); foreach (var c in x.Choix) Choix(f, x, c); return true;
            });
        }
        void Choix(Feuille f, EvenementOuvert x, ChoixOffert c)
        {
            var cases = new List<Case>(); var b = new Bulle(c.Nom, MotsDuPays.Phrase(c.Dit)); if (c.GrenierKg is double kg && kg > 0) { cases.Add(Case.Icone("BarreDuPays/grain", 18)); cases.Add(Case.Valeur(MotsDuPays.Flux(-kg), Ton.Mauvais)); b.Ligne("Grenier", MotsDuPays.Flux(-kg), Ton.Mauvais); }
            foreach (var j in c.Jauges) { var ton = j.Value > 0 ? Ton.Bon : Ton.Mauvais; cases.Add(Case.Icone(MotsDuPays.IconeDeGrandeur(j.Key), 18)); cases.Add(Case.Valeur(MotsDuPays.Signe(j.Value), ton)); b.Ligne(e.Pays != null && e.Pays.Jauges.TryGetValue(j.Key, out var jauge) ? jauge.Nom : MotsDuPays.Phrase(j.Key).TrimEnd('.'), MotsDuPays.Signe(j.Value), ton); }
            foreach (var p in c.Effets) { cases.Add(Case.Icone(MotsDuPays.IconeDuModificateur(p.Cle), 18)); cases.Add(Case.Valeur(MotsDuPays.PourCent(p.Valeur), MotsDuPays.TonDuModificateur(p.Cle, p.Valeur))); b.Ligne(p.Grandeur, MotsDuPays.PourCent(p.Valeur) + (p.Jours is long n ? " · " + TexteDuMonde.Jours(n) : "")); }
            string signe = c.Id == x.ParDefaut ? "AlertesEtOrdres/sablier" : c.GrenierKg > 0 ? "AlertesEtOrdres/grenier" : c.Effets.Count > 0 ? "Cabinet/sceau_cire" : "AlertesEtOrdres/coche"; string id = c.Id, nom = c.Nom;
            f.Choix(new Geste(c.Nom, signe, () => { Fermer(); m.Ordonner(IntentionsDuPays.Trancher(e.Maison, id), nom); }, b).Avec(c.Nom).Si(MotsDuPays.Raison(c.Refus, e.Maison)), cases.ToArray());
        }

        // Une paix proposée : ce qu'on y gagne, ce qu'on y perd, la trêve. Celle que le joueur a envoyée se lit seulement.
        public void Repondre(PropositionLue offre)
        {
            long id = offre.Identifiant; bool recue = offre.A == e.Maison; string nom = e.NomDe(recue ? offre.De : offre.A); Montrer("paix " + id, "Paix proposée", "AlertesEtOrdres/paix", f =>
            {
                var o = e.Offres.FirstOrDefault(p => p.Identifiant == id); if (o == null) return false; var gain = recue ? o.Donne : o.Recoit; var perte = recue ? o.Recoit : o.Donne;
                f.Ligne("Cabinet/ecu", recue ? "Par" : "À", nom); f.Ligne("Cabinet/recevoir", "Vous recevez", MotsDuPays.Cede(e, gain, recue ? o.De : o.A), gain.Vide ? Ton.Sourd : Ton.Bon); f.Ligne("Cabinet/ceder", "Vous cédez", MotsDuPays.Cede(e, perte, e.Maison), perte.Vide ? Ton.Sourd : Ton.Mauvais); f.Ligne("AlertesEtOrdres/sablier", "Trêve", o.TreveAnnees + (o.TreveAnnees > 1 ? " ans" : " an")); if (!recue) return true;
                f.Gestes(new Geste(ACCEPTER, "AlertesEtOrdres/coche", () => { Fermer(); m.Ordonner(IntentionsDuPays.AccepterLaPaix(e.Maison, id), "Paix acceptée"); }, "La guerre finit demain.").Avec("Accepter").Grave(), new Geste(REFUSER, "Cabinet/croix", () => { Fermer(); m.Ordonner(IntentionsDuPays.RefuserLaPaix(e.Maison, id), "Paix refusée"); }, "La guerre continue.").Avec("Refuser"), new Geste(PLUS_TARD, "AlertesEtOrdres/sablier", Fermer, "L'offre reste ouverte, à la page Diplomatie.").Avec("Plus tard")); return true;
            });
        }
    }
}
