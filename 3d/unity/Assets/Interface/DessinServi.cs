using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Dessine ce que le monde écrit : une page du pays, les rangées et les réponses d'une décision. Chaque pièce servie prend sa place, la couleur de son ton et son clic ;
    // aucun nombre, aucun mot ni aucun refus ne se décide ici, et une intention servie se dépose telle quelle.
    public sealed class DessinServi
    {
        const float ECU = 17, PETITE = 18, JAUGE = 66, BOUTON = 26, DANS_LE_BOUTON = 14, AUTOUR_DU_LIBELLE = 24, COCHE = 16;
        readonly EtatDuPays e; readonly MainDuJoueur m;
        ArbreServi arbre;
        public DessinServi(EtatDuPays etat, MainDuJoueur main) { e = etat; m = main; }

        public static Ton De(TonServi t) => t == TonServi.Bon ? Ton.Bon : t == TonServi.Mauvais ? Ton.Mauvais : t == TonServi.Attention ? Ton.Attention : t == TonServi.Sourd ? Ton.Sourd : t == TonServi.Titre ? Ton.Titre : Ton.Normal;
        public static Bulle De(BulleServie b) { var dite = new Bulle(b.Titre, b.Phrase); foreach (var l in b.Lignes) dite.Ligne(l.Libelle, l.Valeur, De(l.Ton)); return dite; }
        // Les armes d'un pays, ou un écu uni à la couleur que la carte lui donne ; nulles sans pays.
        public static Texture Armes(EtatDuPays e, string pays) => pays == null ? null : Blasons.De(e.Armes, pays, CabinetDeCarte.Couleurs?.Couleur(pays) ?? CouleursDesPays.Repli(pays));

        // --- Une page ------------------------------------------------------------------------------------------------------------------------------

        public void Ecrire(Feuille f, PageServie p)
        {
            foreach (var s in p.Sections)
            {
                if (s.Titre != null) f.Section(s.Titre, s.Droite); if (s.Forme == FormeServie.Mesure) foreach (var r in s.Rangees) Mesure(f, r); else if (s.Forme == FormeServie.Arbre) Arbre(f, s.Rangees); else Rangees(f, s.Rangees, s.Forme == FormeServie.Reglage);
                if (s.Rangees.Count == 0 && s.Vide != null) f.Note(s.Vide); if (s.Gestes.Count > 0) f.Gestes(s.Gestes.Select(Geste).ToArray());
            }
        }
        void Mesure(Feuille f, RangeeServie r)
        {
            var dits = r.Cases.Where(c => c.Texte != null).ToList(); f.Mesure(r.Bulle.Titre, r.Icone, r.Nom, string.Join(" · ", dits.Select(c => c.Texte)), dits.Count == 0 ? Ton.Sourd : De(dits[0].Ton), (float?)r.Part, De(r.Bulle), Armes(e, r.Ecu), De(r.Ton));
        }

        // Un arbre : ce qui se prend se dépose d'un clic, ce qui reste à faire mène là où cela se joue, et ce qui attend dit pourquoi.
        void Arbre(Feuille f, IReadOnlyList<RangeeServie> rangees)
        {
            if (rangees.Count == 0) return; if (arbre == null || arbre.Cadre.parent != f.Cadre) arbre = new ArbreServi(f.Cadre, f.Largeur);
            f.Piece(arbre.Cadre, arbre.Ecrire(rangees, r => r.Agir != null ? Geste(r.Agir) : new Geste(r.Nom, r.Icone, r.Vers == null ? (Action)null : () => Mener(r.Vers), De(r.Bulle))));
        }

        // Des rangées, l'une sous l'autre : les textes de leurs cases se rangent en colonnes, comptées depuis la droite, et leurs boutons aussi ; celui que l'une n'a pas garde sa place. Un bouton qui
        // a un libellé, le prix d'un geste ou la somme d'un prêt, l'écrit à côté de son icône. Dans un `reglage`, une coche dit celle qui vaut. Le premier texte d'une rangée, sans icône devant lui, ne
        // prend que sa place : aussi long soit-il, il n'élargit pas la colonne des autres, et cède au nom de la sienne.
        public void Rangees(Feuille f, IReadOnlyList<RangeeServie> rangees, bool reglage = false)
        {
            var larges = new List<float>(); var boutons = new List<float>();
            foreach (var r in rangees) for (int i = 0; i < r.Gestes.Count; i++) { string dit = r.Gestes[r.Gestes.Count - 1 - i].Libelle; float l = dit == null ? BOUTON : f.Mesurer(dit) + DANS_LE_BOUTON + AUTOUR_DU_LIBELLE; if (i == boutons.Count) boutons.Add(l); else boutons[i] = Mathf.Max(boutons[i], l); }
            foreach (var r in rangees) for (int i = 0; i < r.Cases.Count; i++) { string dit = r.Cases[r.Cases.Count - 1 - i].Texte; float l = dit == null || Seul(r, r.Cases.Count - 1 - i) ? 0 : f.Mesurer(dit); if (i == larges.Count) larges.Add(l); else larges[i] = Mathf.Max(larges[i], l); }
            foreach (var r in rangees)
            {
                var cases = new List<Case>(); if (r.Ecu != null) cases.Add(Case.Ecu(Armes(e, r.Ecu), ECU)); else if (r.Icone != null) cases.Add(Case.Icone(r.Icone)); cases.Add(Case.Libelle(r.Nom, De(r.Ton)));
                for (int i = 0; i < r.Cases.Count; i++) { var c = r.Cases[i]; if (c.Icone != null) cases.Add(Case.Icone(c.Icone, PETITE)); if (c.Texte != null) cases.Add(Seul(r, i) ? Case.Valeur(c.Texte, De(c.Ton)).Cedant() : Case.Valeur(c.Texte, De(c.Ton), larges[r.Cases.Count - 1 - i])); }
                if (r.Part is double part) cases.Add(Case.Jauge((float)part, JAUGE, De(r.Ton))); if (reglage) cases.Add(r.Choisie ? Case.Icone("AlertesEtOrdres/coche", COCHE) : Case.Valeur("", Ton.Normal, COCHE));
                for (int i = boutons.Count - 1; i >= 0; i--) cases.Add(i < r.Gestes.Count ? Case.Bouton(Geste(r.Gestes[r.Gestes.Count - 1 - i]), boutons[i], DANS_LE_BOUTON) : Case.Valeur("", Ton.Normal, boutons[i]));
                Action clic = r.Agir != null ? Geste(r.Agir).Agir : r.Vers != null ? () => Mener(r.Vers) : (Action)null; var bulle = De(r.Bulle); if (r.Agir?.Refus != null) { bulle.Non(MotsDuPays.Raison(r.Agir.Refus, e.Maison)); clic = null; }
                f.Rangee(r.Nom, Pieces.LIGNE, bulle, clic, r.Choisie, cases.ToArray());
            }
        }

        static bool Seul(RangeeServie r, int i) => i == 0 && r.Cases[0].Icone == null;

        // --- Un geste ------------------------------------------------------------------------------------------------------------------------------

        // Il dépose son intention, ou mène ailleurs ; celui qui engage se confirme d'abord.
        public Geste Geste(GesteServi g) => new Geste(g.Nom, g.Icone, g.Vers == null && g.Engage ? () => m.Confirmer("geste " + g.Intention, g.Bulle.Titre, g.Icone, g.Bulle.Phrase, g.Intention, g.Nom, null, De(g.Bulle)) : (Action)(() => Faire(g)), De(g.Bulle))
            .Avec(g.Libelle).Si(MotsDuPays.Raison(g.Refus, e.Maison)).Grave(g.Engage);
        // Sans confirmer : le joueur vient de lire ce que la réponse change.
        public void Faire(GesteServi g) { if (g.Vers != null) Mener(g.Vers); else m.Ordonner(g.Intention, g.Nom); }

        // Une réponse à une décision : sur toute la largeur, ce qu'elle change écrit à côté.
        public void Reponse(Feuille f, ChoixServi c, Action avant)
        {
            var g = c.Geste; var cases = new List<Case>(); foreach (var x in c.Cases) { if (x.Icone != null) cases.Add(Case.Icone(x.Icone, PETITE)); if (x.Texte != null) cases.Add(Case.Valeur(x.Texte, De(x.Ton))); }
            f.Choix(new Geste(g.Nom, g.Icone, () => { avant(); Faire(g); }, De(g.Bulle)).Avec(g.Libelle ?? g.Nom).Si(MotsDuPays.Raison(g.Refus, e.Maison)).Grave(g.Engage), cases.ToArray());
        }

        public void Mener(Destination v)
        {
            switch (v.Ou)
            {
                case Destination.PAGE: m.Montrer(v.Quoi, v.Sujet); return;
                case Destination.TERRE: m.Garder(long.Parse(v.Quoi, CultureInfo.InvariantCulture)); return;
                case Destination.PAIX: m.Paix(v.Quoi); return;
                case Destination.DECISION: m.Decider(v.Quoi); return;
                default: m.Ouvrir(v.Quoi == Destination.ARMEES ? PagesDuPays.ARMEES : v.Quoi == Destination.GOUVERNEMENT ? PagesDuPays.PAYS : PagesDuPays.DIPLOMATIE); return;
            }
        }
    }
}
