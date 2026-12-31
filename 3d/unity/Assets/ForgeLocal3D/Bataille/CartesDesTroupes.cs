using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Bataille
{
    // Les troupes du joueur, une carte chacune, au bas de l'écran : son arme, ses hommes debout, son courage, ses traits, ce qu'elle fait. Les piétons d'abord, puis les tireurs, puis les
    // cavaliers. Une carte se clique comme la troupe elle-même.
    public sealed class CartesDesTroupes
    {
        public const string NOM = "Troupes"; public const float HAUTEUR = 82; const float LARGE = 60, ETROITE = 40, ENTRE = 3, ENTRE_LES_ARMES = 12, MARGE = 7, BORDS = 60;
        sealed class Carte { public int troupe; public RectTransform cadre; public Image fond; public RawImage arme, fait; public Text nombre, groupe; public JaugeDeBataille courage, traits; public CanvasGroup voile; public int hommes = -1, plaque = -1, numero = -2; public string icone; public bool perdue; }

        public readonly RectTransform Cadre; readonly ArmeesDeBataille armees; readonly MainDeBataille main; readonly List<Carte> cartes = new List<Carte>(); readonly float[] pleins;
        public int Nombre => cartes.Count;

        public CartesDesTroupes(Transform toile, ArmeesDeBataille armees, MainDeBataille main)
        {
            this.armees = armees; this.main = main; var b = armees.Bataille; pleins = armees.Film.Pas(0).Troupes.Select(t => t.Traits).ToArray(); var miennes = b.Troupes.Where(t => t.Camp == main.Camp).OrderBy(t => t.Arme).ThenBy(t => t.Identifiant).ToList();
            int coupures = miennes.Select(t => t.Arme).Distinct().Count() - 1; float place = EcranDuPays.REFERENCE.x - 2 * BORDS - 2 * MARGE - coupures * ENTRE_LES_ARMES, une = Mathf.Clamp(Mathf.Floor(place / Mathf.Max(1, miennes.Count)) - ENTRE, ETROITE, LARGE);
            Cadre = Pieces.Panneau(toile, NOM, Pieces.BAS_MILIEU, 0, 0, miennes.Count * (une + ENTRE) - ENTRE + coupures * ENTRE_LES_ARMES + 2 * MARGE, HAUTEUR + 2 * MARGE - 4, Plaque.Entete); float x = MARGE; for (int i = 0; i < miennes.Count; i++) { if (i > 0 && miennes[i].Arme != miennes[i - 1].Arme) x += ENTRE_LES_ARMES; cartes.Add(Coudre(miennes[i], x, une)); x += une + ENTRE; }
            Cadre.gameObject.SetActive(miennes.Count > 0);
        }

        Carte Coudre(TroupeDeBataille t, float x, float large)
        {
            var c = new Carte { troupe = t.Identifiant }; c.cadre = SocleInterface.Cadre(Cadre, MotsDeBataille.Arme(t.Arme) + " " + t.Identifiant, x, MARGE - 2, large, HAUTEUR); c.fond = Pieces.Habiller(c.cadre, Plaque.Bouton, true); c.voile = c.cadre.gameObject.AddComponent<CanvasGroup>();
            c.arme = SocleInterface.Icone(c.cadre, MotsDeBataille.SigneDeLArme(t.Arme), (large - 34) / 2, 7, 34); c.fait = SocleInterface.Icone(c.cadre, "Bataille/melee", large - 19, 3, 17); c.fait.enabled = false; c.groupe = Pieces.Ecrire(c.cadre, "Groupe", "", 5, 2, 16, 16, Pieces.PETIT, Ton.Section); c.nombre = Pieces.Ecrire(c.cadre, "Hommes", "", 2, 42, large - 4, 22, Pieces.VALEUR, Ton.Titre, TextAnchor.MiddleCenter, true);
            bool tire = t.Portee > 0; c.courage = new JaugeDeBataille(c.cadre, "Courage", 5, tire ? 65 : 69, large - 10, 6); if (tire) c.traits = new JaugeDeBataille(c.cadre, "Traits", 5, 73, large - 10, 4, bord: 0.5f); var p = c.cadre.gameObject.AddComponent<PieceDeTroupe>(); p.troupe = t.Identifiant; p.main = main; c.cadre.gameObject.AddComponent<Infobulle>().lire = () => Fiche(armees, main, t.Identifiant); return c;
        }

        // Ce qu'on sait d'une troupe, la sienne ou celle d'en face : ce que le monde en compte à cet instant.
        public static Bulle Fiche(ArmeesDeBataille armees, MainDeBataille main, int i)
        {
            var b = armees.Bataille; var t = b.Troupes[i]; var v = armees.Scene.Vues[i]; var e = armees.Film.Pas(Mathf.Min(armees.Film.Intervalle + 1, armees.Film.Dernier)).Troupes[i]; bool sienne = main.ALui(i); var bulle = new Bulle(MotsDeBataille.Arme(t.Arme) + (sienne || main.Camp < 0 ? "" : " ennemis"), MotsDeBataille.Fait(v.attitude).dit);
            bulle.Ligne("Debout", TexteDuMonde.Nombre(armees.Hommes.Debout(i)) + " sur " + TexteDuMonde.Nombre(t.HommesAuDepart)); if (e.Morts + e.Blesses > 0) bulle.Ligne("Morts et blessés", TexteDuMonde.Nombre(e.Morts + e.Blesses)); if (e.Fuyards > 0) bulle.Ligne("Fuyards", TexteDuMonde.Nombre(e.Fuyards));
            bulle.Ligne("Courage", MotsDeBataille.PourCent(1 - v.peur), v.peur > 0.66f ? Ton.Mauvais : v.peur > 0.33f ? Ton.Attention : Ton.Bon).Ligne("Souffle", MotsDeBataille.PourCent(1 - v.fatigue), v.fatigue > 0.66f ? Ton.Mauvais : v.fatigue > 0.33f ? Ton.Attention : Ton.Normal); if (t.Portee > 0) bulle.Ligne("Traits par homme", TexteDuMonde.Nombre(Mathf.RoundToInt(e.Traits)), e.Traits < 1 ? Ton.Mauvais : Ton.Normal); return bulle;
        }

        public void Afficher()
        {
            foreach (var c in cartes)
            {
                int i = c.troupe; var v = armees.Scene.Vues[i]; int hommes = armees.Hommes.Debout(i); if (hommes != c.hommes) { c.hommes = hommes; c.nombre.text = TexteDuMonde.Nombre(hommes); } bool perdue = !main.Presente(i); if (perdue != c.perdue) { c.perdue = perdue; c.voile.alpha = perdue ? 0.42f : 1; }
                string icone = MotsDeBataille.Fait(v.attitude).icone; if (icone != c.icone) { c.icone = icone; c.fait.enabled = icone != null; if (icone != null) c.fait.texture = SocleInterface.Planche(icone); c.nombre.color = Pieces.Couleur(v.attitude == Attitude.Deroute ? Ton.Mauvais : Ton.Titre); }
                float courage = perdue ? 0 : 1 - v.peur; c.courage.Montrer(courage, MotsDeBataille.Courage(courage)); if (c.traits != null) c.traits.Montrer(armees.Film.Pas(armees.Film.Intervalle).Troupes[i].Traits / Mathf.Max(1, pleins[i]), SocleInterface.Couleur("or-clair"));
                int numero = main.GroupeDe(i); if (numero != c.numero) { c.numero = numero; c.groupe.text = numero < 0 ? "" : ((numero + 1) % 10).ToString(); } int plaque = main.Choisies.Contains(i) ? 2 : main.Survolee == i ? 1 : 0; if (plaque != c.plaque) { c.plaque = plaque; c.fond.sprite = MatieresCabinet.De(plaque == 2 ? Plaque.Choisi : plaque == 1 ? Plaque.Survol : Plaque.Bouton); }
            }
        }
    }

    // Ce qu'on ordonne aux troupes choisies, et qui mène : le joueur ou son capitaine. Aller, attaquer et ranger la ligne se font à la souris, sur le champ.
    public sealed class BarreDesOrdres
    {
        public const string NOM = "Ordres", CONFIER = "Confier au capitaine", REPRENDRE = "Reprendre la main", TOUTES = "Toutes les troupes", HALTE = "Halte", CHARGER = "Charger", REPLIER = "Se replier", AIDE = "À la souris", GARNIR = "Garnir un mur", ESCALADER = "Escalader un mur", ENFONCER = "Enfoncer une porte"; const float COTE = 40, ENTRE = 4, MARGE = 6, LIBELLE = 210; const string RIEN = "Aucune troupe choisie.";
        public readonly RectTransform Cadre; readonly MainDeBataille main; readonly BoutonIcone toutes, halte, charger, replier, capitaine, aide, mur, porte; readonly Action confier; (bool, bool, string, int)? montre;

        public BarreDesOrdres(Transform toile, MainDeBataille main, Action confier, float dessus)
        {
            this.main = main; this.confier = confier; int N = 5 + (main.Murs == null ? 0 : main.Murs.Assaille ? 2 : 1); Cadre = Pieces.Panneau(toile, NOM, Pieces.BAS_MILIEU, 0, dessus, 2 * MARGE + N * (COTE + ENTRE) + 8 + LIBELLE, COTE + 2 * MARGE, Plaque.Entete); float x = MARGE; BoutonIcone Un(float large) { var b = new BoutonIcone(Cadre, large, COTE, 28).Placer(x, MARGE); x += large + ENTRE; return b; }
            aide = Un(COTE); toutes = Un(COTE); halte = Un(COTE); charger = Un(COTE); if (main.Murs != null) { mur = Un(COTE); if (main.Murs.Assaille) porte = Un(COTE); } replier = Un(COTE); x += 8; capitaine = Un(LIBELLE);
            var gestes = new Bulle(AIDE).Ligne("Choisir", "clic, ou un cadre").Ligne("Toutes celles d'une arme", "deux clics").Ligne("Aller, attaquer", "clic droit"); if (main.Murs != null) gestes.Ligne("Mur, porte, brèche", "clic droit dessus"); gestes.Ligne("Ranger en ligne", "tirer au clic droit").Ligne("Se tourner, se pencher", "bouton du milieu").Ligne("Approcher", "molette").Ligne("Glisser", "Z Q S D").Ligne("Former un groupe", "Ctrl + 1 à 9").Ligne("Le reprendre", "1 à 9").Ligne("Cacher l'écran", "H"); aide.Regler(new Geste(AIDE, "Bataille/souris", () => { }, gestes));
        }

        // L'écran a changé de taille : les libellés se mesurent de nouveau.
        public void Remesurer() { foreach (var b in new[] { aide, toutes, halte, charger, mur, porte, replier, capitaine }) if (b?.Geste != null) b.Regler(b.Geste); }

        // `menee` : le joueur donne les ordres ; `refus` : pourquoi personne n'en donne plus.
        public void Afficher(bool menee, string refus)
        {
            bool tenues = main.Choisies.Count > 0; int echelles = main.Murs?.Echelles ?? 0; var neuf = (menee, tenues, refus + main.Attente, echelles); if (montre == neuf) return; montre = neuf; string non = refus ?? (!menee ? "Votre capitaine mène la bataille." : tenues ? null : RIEN);
            toutes.Regler(new Geste(TOUTES, "BarreDuPays/hommes", main.ToutPrendre, "Les choisit toutes.", "Ctrl + A")); halte.Regler(new Geste(HALTE, "Bataille/tenir", main.Tenir, "Tenir sur place, face à l'ennemi.", "Retour arrière").Si(non)); charger.Regler(new Geste(CHARGER, "Bataille/charger", () => main.Viser(), "Au contact de l'ennemi qu'on montrera, tireurs compris.").Si(non).Tenu(main.Attente == OrdreDeTroupe.CHARGER));
            if (mur != null) { bool assaille = main.Murs.Assaille; string ordre = assaille ? OrdreDeTroupe.ESCALADER : OrdreDeTroupe.GARNIR; mur.Regler(new Geste(assaille ? ESCALADER : GARNIR, assaille ? "Bataille/echelle" : "Bataille/garnison", () => main.Viser(ordre), assaille ? new Bulle(ESCALADER, "Celui qu'on montrera.").Ligne("Échelles en réserve", TexteDuMonde.Nombre(echelles), echelles > 0 ? Ton.Normal : Ton.Mauvais) : new Bulle(GARNIR, "Celui qu'on montrera.")).Si(non).Tenu(main.Attente == ordre)); }
            if (porte != null) porte.Regler(new Geste(ENFONCER, "Bataille/belier", () => main.Viser(OrdreDeTroupe.ENFONCER), new Bulle(ENFONCER, "Celle qu'on montrera.").Ligne("Béliers", TexteDuMonde.Nombre(main.Murs.Beliers))).Si(non).Tenu(main.Attente == OrdreDeTroupe.ENFONCER));
            replier.Regler(new Geste(REPLIER, "Bataille/replier", main.SeReplier, "Quitter le champ en bon ordre.").Si(non));
            capitaine.Regler(new Geste(menee ? CONFIER : REPRENDRE, "Bataille/capitaine", confier, menee ? "Il donne les ordres à votre place. Vous reprenez la main quand vous voulez." : "Vous donnez de nouveau les ordres.").Avec(menee ? CONFIER : REPRENDRE).Si(refus).Tenu(!menee && refus == null));
        }
    }

    // Le temps de la bataille, en haut à droite : la pause, quatre allures, la carte et le menu.
    public sealed class TempsDeBataille
    {
        public const string NOM = "Temps de la bataille", PAUSE = "Pause / Reprendre", CARTE = "Revenir à la carte", MENU = "Menu"; static readonly string[] ALLURES = { "lente", "ordinaire", "rapide", "la plus rapide" };
        public readonly RectTransform Cadre; readonly BoutonIcone pause; readonly Image[] pointes = new Image[Meneur.VITESSES.Length]; readonly Meneur meneur; (bool, float, bool)? montre;

        public TempsDeBataille(Transform toile, Meneur meneur, Action carte, Action menu)
        {
            this.meneur = meneur; Cadre = Pieces.Panneau(toile, NOM, Pieces.HAUT_DROITE, 0, 0, 218, 46, Plaque.Entete); pause = new BoutonIcone(Cadre, 36, 34, 22).Placer(7, 6);
            for (int i = 0; i < pointes.Length; i++)
            {
                float allure = Meneur.VITESSES[i]; string nom = "Allure " + ALLURES[i]; var cadre = SocleInterface.Cadre(Cadre, "Allure " + (i + 1), 50 + 18 * i, 6, 18, 34); var surface = cadre.gameObject.AddComponent<Image>(); surface.color = Color.clear; var b = cadre.gameObject.AddComponent<Button>(); b.transition = Selectable.Transition.None; b.navigation = new Navigation { mode = Navigation.Mode.None }; b.onClick.AddListener(() => { meneur.Vitesse = allure; meneur.Reprendre(); });
                pointes[i] = Pieces.Habiller(SocleInterface.Cadre(cadre, "Pointe", 2, 7, 14, 20), Plaque.Pointe); pointes[i].type = Image.Type.Simple; cadre.gameObject.AddComponent<Infobulle>().contenu = new Bulle(nom, null, "+ et −");
            }
            new BoutonIcone(Cadre, 36, 34, 22).Placer(134, 6).Regler(new Geste(CARTE, "ModesDeCarte/politique", carte, "La bataille s'arrête et vous attend.")); new BoutonIcone(Cadre, 36, 34, 22).Placer(174, 6).Regler(new Geste(MENU, "Cabinet/rouage", menu, "Le son, la taille de l'écran, quitter.", "Échap"));
        }

        public void Afficher()
        {
            var neuf = (meneur.EnPause, meneur.Vitesse, meneur.Finie); if (montre == neuf) return; montre = neuf; pause.Regler(new Geste(PAUSE, meneur.EnPause ? "AlertesEtOrdres/vitesse" : "AlertesEtOrdres/pause", meneur.Basculer, new Bulle(PAUSE, null, "Espace")).Tenu(meneur.EnPause).Si(meneur.Finie ? "La bataille est finie." : null));
            for (int i = 0; i < pointes.Length; i++) pointes[i].color = meneur.Vitesse >= Meneur.VITESSES[i] ? meneur.EnPause ? SocleInterface.Couleur("laiton") : SocleInterface.Couleur("or-clair") : SocleInterface.Couleur("trait");
        }
    }
}
