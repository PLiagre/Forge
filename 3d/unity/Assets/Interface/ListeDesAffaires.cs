using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // À droite, ce que le pays a en cours : la bataille qui l'attend, ses armées, les sièges, ses chantiers, ses guerres. Une ligne chacun, avec ce qui avance à son pied ; un clic y
    // mène. Au-delà de quelques lignes, la suite se lit à la page qui la détaille. Sans rien en cours, la liste ne se montre pas.
    public sealed class ListeDesAffaires
    {
        public const string NOM = "Affaires en cours"; public const float LARGEUR = 278, X = 4, Y = 88;
        const float MARGE = 8; const int AU_PLUS = 6;

        public readonly RectTransform Cadre; readonly Feuille feuille; readonly EtatDuPays e; readonly MainDuJoueur m; int version = -1; long? choisie;

        public ListeDesAffaires(Transform toile, EtatDuPays etat, MainDuJoueur main)
        {
            e = etat; m = main; Cadre = Pieces.Panneau(toile, NOM, Pieces.HAUT_DROITE, X, Y, LARGEUR, 100); feuille = new Feuille(SocleInterface.Cadre(Cadre, "Page", MARGE, 0, LARGEUR - 2 * MARGE, 0), LARGEUR - 2 * MARGE); Cadre.gameObject.SetActive(false);
        }

        // Un château porte son nom, puis celui de l'étape qui monte : la liste n'a la place que du sien, l'infobulle dit les deux.
        static string Court(string nom) { int i = nom.IndexOf(" : ", StringComparison.Ordinal); return i < 0 ? nom : nom.Substring(0, i); }

        // À chaque image ; `armee` : celle que le joueur tient, dont la ligne reste allumée.
        public void Afficher(long? armee = null)
        {
            if (version == e.Version && choisie == armee) return; version = e.Version; choisie = armee; var f = feuille; f.Commencer(4); bool vide = true;
            void Partie<T>(string titre, string page, IReadOnlyList<T> tous, Action<T> ligne)
            {
                if (tous.Count == 0) return; vide = false; f.Section(titre, TexteDuMonde.Nombre(tous.Count)); foreach (var x in tous.Take(AU_PLUS)) ligne(x);
                int reste = tous.Count - AU_PLUS; if (reste > 0) f.Rangee(titre + " : la suite", PagesDuPays.Vers(page), () => m.Ouvrir(page), Case.Libelle("et " + TexteDuMonde.Nombre(reste) + (reste > 1 ? " autres" : " autre"), Ton.Sourd));
            }
            Partie("Batailles", PagesDuPays.ARMEES, e.Batailles.Where(b => b.Retient).ToList(), b => f.Rangee(MotsDeLaGuerre.Titre(e, b), MotsDeLaGuerre.DeLaBataille(e, b), () => m.Bataille(b.Identifiant), Case.Icone(MotsDeLaGuerre.ENGAGER), Case.Libelle(e.NomDuLieu(b)), Case.Valeur(TexteDuMonde.Nombre(e.MonCamp(b).Hommes) + " contre " + TexteDuMonde.Nombre(b.Contre(e.MonCamp(b)).Hommes), Ton.Mauvais)));
            if (e.Ordres != null) Partie("Armées", PagesDuPays.ARMEES, e.Ordres.Armees, a => f.Rangee(PagesDuPays.NomDArmee(e, a), Pieces.LIGNE, PagesDuPays.DArmee(e, a), () => m.Armee(a.Identifiant), armee == a.Identifiant, Case.Icone(PagesDuPays.IconeDArmee(a)), Case.Libelle(PagesDuPays.NomDArmee(e, a)), Case.Valeur(TexteDuMonde.Nombre(a.Hommes), Ton.Sourd)));
            Partie("Sièges", PagesDuPays.ARMEES, e.Sieges.ToList(), s => f.Rangee(e.NomDuLieu(s.CellId), PagesDuPays.DuSiege(e, s), () => m.Garder(s.CellId), Case.Icone("AlertesEtOrdres/siege"), Case.Libelle(e.NomDuLieu(s.CellId)), Case.Valeur(TexteDuMonde.Nombre(s.Restent), e.EstDesSiens(s.Defenseur) ? Ton.Mauvais : Ton.Sourd), Case.Avance(s.Habitants > 0 ? (float)s.Restent / s.Habitants : 0, e.EstDesSiens(s.Defenseur) ? Ton.Mauvais : Ton.Normal)));
            if (e.Registre != null) Partie("Chantiers", PagesDuPays.CHANTIERS, e.Registre.Chantiers, c => f.Rangee(c.Nom, PagesDuPays.DuChantier(c), () => m.Chantier(c), Case.Icone(PagesDuPays.IconeDeChantier(c)), Case.Libelle(Court(c.Nom)), Case.Valeur(c.Arret == null ? TexteDuMonde.Jours(c.Jours) : "arrêté", c.Arret == null ? Ton.Sourd : Ton.Mauvais), Case.Avance((float)c.Part, c.Arret == null ? Ton.Normal : Ton.Mauvais)));
            Partie("Guerres", PagesDuPays.DIPLOMATIE, e.Guerres.ToList(), g => { string nom = e.NomDe(g.Adversaire(e.Maison)); f.Rangee(nom, PagesDuPays.DeLaGuerre(e, g), () => m.Ouvrir(PagesDuPays.DIPLOMATIE), Case.Icone("ModesDeCarte/guerres"), Case.Libelle(nom), Case.Valeur(TexteDuMonde.Jours(Math.Max(0, e.Tick - g.Debut)), Ton.Sourd)); });
            Cadre.sizeDelta = new Vector2(LARGEUR, f.Finir(6)); if (Cadre.gameObject.activeSelf == vide) Cadre.gameObject.SetActive(!vide);
        }
    }
}
