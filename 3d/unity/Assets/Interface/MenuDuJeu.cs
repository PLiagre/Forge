using System;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Le menu : le son, la taille de l'interface, l'écran, quitter. Il s'ouvre sous le bloc du temps et n'arrête pas le monde : la pause a son bouton.
    public sealed class MenuDuJeu
    {
        public const string NOM = "Menu", QUITTER = "Quitter le jeu", PLEIN_ECRAN = "Plein écran", REPRENDRE = "Revenir au jeu"; public const float LARGEUR = 320;
        // La toile se dessine pour 1080 points de haut ; la grossir revient à en demander moins.
        public const int TAILLE_MINIMALE = 80, TAILLE_MAXIMALE = 140, PAS_DE_TAILLE = 10; const string CLE_DE_LA_TAILLE = "forge.interface.taille", CLE_DU_VOLUME = "forge.volume";

        public readonly RectTransform Cadre; readonly Feuille feuille; readonly Action<int> tailler; readonly Action quitter; public bool Ouvert => Cadre.gameObject.activeSelf;

        // `tailler` : donne sa taille à la toile, en pour cent.
        public MenuDuJeu(Transform toile, Action<int> tailler, Action quitter)
        {
            this.tailler = tailler; this.quitter = quitter; Cadre = Pieces.Panneau(toile, NOM, Pieces.HAUT_DROITE, 4, 88, LARGEUR, 100); Pieces.Entete(Cadre, "Cabinet/rouage", NOM, Fermer, "Ferme le menu."); feuille = new Feuille(SocleInterface.Cadre(Cadre, "Page", 10, Pieces.ENTETE + 2, LARGEUR - 20, 0), LARGEUR - 20); Cadre.gameObject.SetActive(false);
        }

        // Les réglages d'une partie valent pour les suivantes.
        public static int Taille { get => Mathf.Clamp(PlayerPrefs.GetInt(CLE_DE_LA_TAILLE, 100), TAILLE_MINIMALE, TAILLE_MAXIMALE); private set => PlayerPrefs.SetInt(CLE_DE_LA_TAILLE, value); }
        public static void Rappeler() => AudioListener.volume = Mathf.Clamp01(PlayerPrefs.GetFloat(CLE_DU_VOLUME, AudioListener.volume));

        public void Basculer() { if (Ouvert) Fermer(); else Ouvrir(); }
        public void Ouvrir() { Cadre.SetAsLastSibling(); Cadre.gameObject.SetActive(true); Ecrire(); }
        public void Fermer() => Cadre.gameObject.SetActive(false);

        void Ecrire()
        {
            var f = feuille; f.Commencer(); f.Section("Son"); f.Quantite("Volume", "Cabinet/cloche", Mathf.Round(AudioListener.volume * 100), 100, v => TexteDuMonde.Nombre((long)v) + " %", v => { AudioListener.volume = v / 100; PlayerPrefs.SetFloat(CLE_DU_VOLUME, v / 100); }, new Bulle("Volume du jeu"));
            f.Section("Interface"); int pas = (TAILLE_MAXIMALE - TAILLE_MINIMALE) / PAS_DE_TAILLE; f.Quantite("Taille de l'interface", "Cabinet/loupe", (Taille - TAILLE_MINIMALE) / PAS_DE_TAILLE, pas, v => TexteDuMonde.Nombre(TAILLE_MINIMALE + (long)v * PAS_DE_TAILLE) + " %", v => { Taille = TAILLE_MINIMALE + (int)v * PAS_DE_TAILLE; tailler(Taille); }, new Bulle("Taille de l'interface"));
            f.Rangee(PLEIN_ECRAN, new Bulle(PLEIN_ECRAN, "Ou dans une fenêtre."), () => { Screen.fullScreen = !Screen.fullScreen; Ecrire(); }, Case.Icone("Cabinet/cadre"), Case.Libelle(PLEIN_ECRAN), Screen.fullScreen ? Case.Icone("AlertesEtOrdres/coche", 16) : Case.Icone("Cabinet/plus", 16, SocleInterface.Couleur("sourd")));
            f.Gestes(new Geste(REPRENDRE, "AlertesEtOrdres/vitesse", Fermer, new Bulle(REPRENDRE, null, "Échap")).Avec("Reprendre"), new Geste(QUITTER, "Cabinet/quitter", () => quitter(), "Ferme le jeu.").Avec("Quitter")); Cadre.sizeDelta = new Vector2(LARGEUR, Pieces.ENTETE + 2 + f.Finir(8));
        }
    }
}
