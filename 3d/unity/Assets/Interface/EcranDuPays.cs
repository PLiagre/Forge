using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Interface
{
    // L'écran du pays, le même sur la carte et dans la ville : sa toile, le bandeau, le temps, les alertes, la petite fenêtre et le menu, avec ce qu'ils lisent et
    // ce qu'ils ordonnent. Il relit le monde chaque seconde, et aussitôt après un ordre reçu. Un événement neuf s'ouvre une fois et arrête le temps ; remis à
    // plus tard, il attend parmi les alertes. Celui qui porte l'écran (la carte, la ville) dit où mènent une terre, une armée et une page.
    public sealed class EcranDuPays
    {
        public const string NOM = "Cabinet"; public const double PERIODE_S = 1, PERIODE_DES_NOMS_S = .25;
        // La toile se dessine pour ces points ; le menu la grossit en en demandant moins. Un écran plus large ou plus haut en donne davantage, jamais moins.
        public static readonly Vector2 REFERENCE = new Vector2(1920, 1080);

        public readonly GameObject Objet; public readonly Canvas Toile; public readonly RectTransform Cadre; readonly CanvasScaler echelle; readonly ReglageDuTemps temps; readonly NomsDesTerres noms;
        public LecturePartie Partie; public readonly EtatDuPays Etat = new EtatDuPays(); public readonly MainDuJoueur Main = new MainDuJoueur();
        public readonly BandeauDuMonde Bandeau; public readonly BlocDuTemps Temps; public readonly RangeeDAlertes Alertes; public readonly FenetreAChoix Fenetre; public readonly MenuDuJeu Menu;
        // À gauche du menu, le geste de la vue : revenir sur sa capitale, ou de la ville à la carte. Caché tant que rien ne lui est donné.
        public readonly BoutonIcone Vue; readonly BoutonIcone duMenu;

        // Le dernier événement ouvert de lui-même : il ne se rouvre pas en passant de la carte à la ville.
        static string ouvert;
        readonly HashSet<long> attendus = new HashSet<long>(); double maintenant, prochaine, prochainNom; int nommes, marquee = -1;
        // L'échelle de la toile à la dernière écriture : la largeur d'un texte change avec elle, et une boîte prise à la mesure d'avant ne le tient plus.
        float mesuree;

        // `depot` : celui des ordres ; `noms` : ceux des lieux que le registre ne nomme pas. Nuls, ils manquent, et rien ne part ni ne se nomme.
        public EcranDuPays(Transform parent, LecturePartie partie, ReglageDuTemps temps, Depot depot = null, NomsDesTerres noms = null)
        {
            this.temps = temps; this.noms = noms; Partie = partie; Objet = new GameObject(NOM, typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster)); Objet.transform.SetParent(parent, false); Cadre = (RectTransform)Objet.transform;
            Toile = Objet.GetComponent<Canvas>(); Toile.renderMode = RenderMode.ScreenSpaceOverlay; Toile.sortingOrder = 10; echelle = Objet.GetComponent<CanvasScaler>(); echelle.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize; echelle.screenMatchMode = CanvasScaler.ScreenMatchMode.Expand;
            MenuDuJeu.Rappeler(); Tailler(MenuDuJeu.Taille);
            Etat.LireLeNom = LireLeNom; Main.Depot = depot; if (depot != null) depot.Accepte = () => prochaine = 0;
            Bandeau = new BandeauDuMonde(Cadre, Etat, Main); Temps = new BlocDuTemps(Cadre, Etat, temps); Alertes = new RangeeDAlertes(Cadre, Etat, Main, Suivre); Fenetre = new FenetreAChoix(Cadre, Etat, Main); Menu = new MenuDuJeu(Cadre, Tailler, Quitter);
            Main.Demander = Fenetre.Demander; Main.Offre = Fenetre.Repondre;
            Vue = new BoutonIcone(Temps.Droite, 36, 32, 20); Vue.Montrer(false); duMenu = new BoutonIcone(Temps.Droite, 36, 32, 20).Placer(40, 0); DuMenu();
        }

        // L'échelle prend effet aussitôt : un texte se mesure à sa vraie taille dès sa première écriture.
        void Tailler(int taille) { echelle.enabled = false; echelle.referenceResolution = REFERENCE * 100 / taille; echelle.enabled = true; }
        // Ces pixels de l'écran, en points de la toile.
        public Vector2 EnPoints(Vector2 pixels) => pixels / Mathf.Min(pixels.x / echelle.referenceResolution.x, pixels.y / echelle.referenceResolution.y);
        void DuMenu() { if (duMenu.Geste == null || duMenu.Geste.Choisi != Menu.Ouvert) duMenu.Regler(new Geste(MenuDuJeu.NOM, "Cabinet/rouage", Menu.Basculer, new Bulle(MenuDuJeu.NOM, null, "Échap")).Tenu(Menu.Ouvert)); }
        void Quitter() => Fenetre.Demander(new Demande("quitter", MenuDuJeu.QUITTER, "Cabinet/quitter", null, new Geste("Quitter", "Cabinet/quitter", Application.Quit, "Ferme le jeu.", "Entrée").Avec("Quitter").Grave(), new Geste("Rester", "Cabinet/croix", () => { }, "Revient au jeu.", "Échap").Avec("Rester")));

        // --- Lire ----------------------------------------------------------------------------------------------------------------------------------

        // À chaque image, avant d'afficher : relit le monde quand son tour vient, et ramasse les reçus et les noms.
        public void Lire(double t)
        {
            maintenant = t; if (Partie != null && !Partie.Occupee && t >= prochaine) { prochaine = t + PERIODE_S; _ = Partie.Actualiser(); } Main.Depot?.Pas(); if (noms == null) return;
            // Une terre à la fois : la première attendue se lit, puis la suivante. Une terre que le monde refuse n'attend plus ; l'écran la redemandera.
            while (attendus.Count > 0) { long cellule = attendus.First(); noms.Nom(cellule, 0, t); if (noms.Raison(cellule, 0) == NomsDesTerres.NomEnLecture) break; attendus.Remove(cellule); }
            if (noms.Version != nommes && t >= prochainNom) { nommes = noms.Version; prochainNom = t + PERIODE_DES_NOMS_S; Etat.Recrire(); }
        }
        // Relit le monde sans attendre la seconde : le joueur vient d'agir.
        public void Relire() => prochaine = 0;

        string LireLeNom(long cellule, long rang) { if (noms == null) return null; string nom = noms.Nom(cellule, rang, maintenant); if (nom == null && noms.Raison(cellule, rang) == NomsDesTerres.NomEnLecture) attendus.Add(cellule); return nom; }

        // --- Afficher ------------------------------------------------------------------------------------------------------------------------------

        // `terres` et `guerres` : ce que la carte lit de son côté ; `couleur` : celle qu'elle donne au pays ; `choisi` : le pays pris, tant que le monde n'a pas servi sa maison.
        public void Afficher(TerresDeLaCarte terres = null, GuerresLues guerres = null, Color? couleur = null, string choisi = null)
        {
            if (mesuree != Toile.scaleFactor) { mesuree = Toile.scaleFactor; Etat.Recrire(); }
            Etat.Lire(Partie, terres, guerres); Bandeau.Afficher(couleur, choisi); if (marquee != Etat.Version) { marquee = Etat.Version; Temps.Marquer(Echeances()); } Temps.Afficher(); Alertes.Afficher(maintenant); Ouvrir(); Fenetre.Afficher(); DuMenu();
        }

        // Ce que l'année réserve au pays : ses chantiers, ce qu'il doit trancher, ses trêves qui finissent.
        IEnumerable<Echeance> Echeances()
        {
            if (Etat.Registre != null) foreach (var c in Etat.Registre.Chantiers.Where(c => c.Arret == null)) yield return new Echeance { Icone = PagesDuPays.IconeDeChantier(c), Dit = c.Nom, Jours = c.Jours, Clic = () => Main.Chantier(c), Ton = Ton.Bon };
            if (Etat.Evenement is EvenementOuvert x) yield return new Echeance { Icone = "AlertesEtOrdres/evenement", Dit = x.Nom, Jours = x.FermeAuTick - Etat.Tick, Clic = () => Fenetre.Trancher(x), Ton = Ton.Attention };
            if (Etat.Date is DateDuMonde ici) foreach (var t in Etat.Treves) yield return new Echeance { Icone = "AlertesEtOrdres/paix", Dit = "Fin de la trêve : " + Etat.NomDe(t.Avec(Etat.Maison)), Jours = BlocDuTemps.Entre(ici, t.Fin), Clic = () => Main.Ouvrir(PagesDuPays.DIPLOMATIE) };
        }

        // Un événement neuf s'ouvre dès que la petite fenêtre est libre, et le temps s'arrête : il se tranche, ou se remet à plus tard.
        void Ouvrir()
        {
            var x = Etat.Evenement; if (x == null || x.Cle == ouvert || Fenetre.Ouverte) return; ouvert = x.Cle; Fenetre.Trancher(x); if (temps.JoursParSeconde() > 0) temps.Regler(0);
        }

        // Celui qui porte l'écran y mène lui-même les alertes de son ressort : dans la ville, là où le feu a pris. Rend faux pour les autres.
        public Func<AlerteLue, CasDAlerte, bool> Mener = (a, c) => false;
        // Un clic sur une alerte mène là où l'on y répond ; sa terre est déjà au milieu de la carte.
        void Suivre(AlerteLue a, CasDAlerte c)
        {
            if (Mener(a, c)) return;
            if (a.Sorte == "evenement" && Etat.Evenement != null) { Fenetre.Trancher(Etat.Evenement); return; }
            if (c.Proposition is long id && Etat.Offres.FirstOrDefault(o => o.Identifiant == id) is PropositionLue offre) { Fenetre.Repondre(offre); return; }
            if (c.Armee is long armee && Etat.Ordres != null && Etat.Ordres.Armees.Any(o => o.Identifiant == armee)) { Main.Armee(armee); return; }
            switch (a.Sorte) { case "chantier": case "acheve": Main.Ouvrir(PagesDuPays.CHANTIERS); return; case "grenier": Main.Ouvrir(PagesDuPays.ECONOMIE); return; case "guerre": case "paix": Main.Ouvrir(PagesDuPays.DIPLOMATIE); return; }
            if (c.CellId is long cellule) Main.Garder(cellule);
        }

        // --- Le clavier ----------------------------------------------------------------------------------------------------------------------------

        // Échap ferme ce qui est devant : la petite fenêtre, puis le menu. Rend faux s'il ne restait rien à fermer.
        public bool Reculer() { if (Fenetre.Ouverte) { Fenetre.Fermer(); return true; } if (Menu.Ouvert) { Menu.Fermer(); return true; } return false; }

        // Le clavier appartient à une saisie en cours ; une commande choisie par la touche Tab garde Entrée pour elle.
        public static bool Saisie => EventSystem.current != null && EventSystem.current.currentSelectedGameObject is GameObject choisi && choisi != null && choisi.TryGetComponent<InputField>(out var champ) && champ.isFocused;
        public static bool CommandeChoisie => EventSystem.current != null && EventSystem.current.currentSelectedGameObject != null;

        // La touche Tab passe d'une commande à la suivante, dans la petite fenêtre ou le menu quand l'un d'eux est ouvert, sur tout l'écran sinon.
        public void Parcourir(bool inverse)
        {
            if (EventSystem.current == null) return; Transform ou = Fenetre.Ouverte ? Fenetre.Cadre : Menu.Ouvert ? Menu.Cadre : (Transform)Cadre; var choix = ou.GetComponentsInChildren<Selectable>().Where(s => s.IsActive() && s.IsInteractable()).ToArray(); if (choix.Length == 0) return;
            int ici = Array.FindIndex(choix, s => s.gameObject == EventSystem.current.currentSelectedGameObject), suivant = ici < 0 ? inverse ? choix.Length - 1 : 0 : (ici + (inverse ? -1 : 1) + choix.Length) % choix.Length; EventSystem.current.SetSelectedGameObject(choix[suivant].gameObject);
        }

        // --- Le contrôle ---------------------------------------------------------------------------------------------------------------------------

        // Les commandes de la toile, cachées comprises, qui ne disent pas ce qu'elles font, ou qu'aucune icône ne repère. Une rangée que rien ne
        // rend cliquable n'est pas une commande.
        public static string[] CommandesMuettes(Transform toile)
        {
            Bulle Dite(Button b) => b.TryGetComponent<Infobulle>(out var i) ? i.Contenu : null; var boutons = toile.GetComponentsInChildren<Button>(true).Where(b => b.interactable || Dite(b)?.Refus != null).ToArray(); if (boutons.Length == 0) throw new ArgumentException("aucune commande à l'écran");
            return boutons.Where(b => string.IsNullOrWhiteSpace(Dite(b)?.EnTexte) || b.GetComponentInChildren<RawImage>(true) == null && b.GetComponentsInChildren<Image>(true).Length < 2).Select(b => b.name).ToArray();
        }

        public void Detruire() { Main.Depot = null; if (Objet != null) Pieces.Detruire(Objet); }
    }
}
