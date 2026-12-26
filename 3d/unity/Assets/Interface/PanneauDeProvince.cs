using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Le panneau de la province gardée sur la carte : son écu et son nom ; ses habitants, sa réserve, son relief ; ce qu'elle récolte
    // face à ce qu'elle mange ; ses bâtiments ; ce qui la modifie ; et les gestes que le joueur peut y faire. Un clic sur un bâtiment
    // absent le commande, un clic sur « Améliorer » paie l'amélioration : le monde les applique au jour suivant, et la carte du bâtiment
    // le dit dès qu'elle est relue. Un geste impossible est grisé et dit pourquoi au survol. Tout vient de `/province`
    // (`ClientProvince`) et du pays que `/terres` donne au bourg ; le panneau ne décide aucun nombre.
    public sealed class PanneauDeProvince : MonoBehaviour
    {
        public const string PROVINCE = "Nom de la province", PAYS = "Pays et seigneur", RELIEF_NON_SERVI = "Relief inconnu", SANS_MODIFICATEUR = "Aucun", EN_PLACE = "En place", ORDRE_DONNE = "Ordre donné";
        public const string AMELIORER = "Améliorer la province", LEVER = "Lever une armée", DECLARER = "Déclarer la guerre à ce pays", VILLE = "Entrer dans la ville de la province", MESSAGE = "Message de la province";
        public const string EN_LECTURE = "Lecture de la province…", SANS_SEIGNEUR = "Sans seigneur", SEIGNEUR_LOCAL = "Seigneur local", PAYS_EN_LECTURE = "Pays en lecture…", LA_CAPITALE_SEULE = "Vos hommes se lèvent dans votre capitale.";
        public const string CHOIX_EN_ATTENTE = "Votre pays commence quand vous lancez le temps.";
        public const float X = 1312, LARGEUR = 584;
        public const double PERIODE_S = 1;
        const float BORD = 24, DEDANS = LARGEUR - 2 * BORD, ENTETE = 84, GRISE = .5f, HAUTEUR_D_UNE_PLAQUE = 44, PAS_DES_PLAQUES = 50;
        // Le bois éteint d'un geste impossible, opaque : son texte reste lisible sur le papier du panneau.
        static readonly Color ETEINT = new Color(.36f, .34f, .31f, 1f);
        const int MODIFICATEURS_MAX = 8;
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);
        // L'icône de chaque nature de bâtiment, prise dans les planches ; une nature neuve prend celle du chantier.
        static readonly Dictionary<string, string> ICONES = new Dictionary<string, string> { ["moulin"] = "ModesDeCarte/vivres", ["marche"] = "BarreDuPays/tresor", ["grange"] = "AlertesEtOrdres/grenier", ["caserne"] = "BarreDuPays/hommes" };

        // Les lectures et le dépôt, remplaçables par un test ; ils se font hors du fil principal.
        public Func<long, string, Lecture<ProvinceLue>> Lire { get; set; }
        public Func<string, RecuIntention> Deposer { get; set; }
        public ProvinceLue Montree { get; private set; }
        public RectTransform Panneau { get; private set; }
        public bool LectureEnVol => vol != null && !vol.IsCompleted;
        public bool DepotEnVol => depot != null && !depot.IsCompleted;
        public string PaysAffiches => pays.text;
        public string MessageAffiche => message.gameObject.activeSelf ? message.text : "";

        sealed class Carte { public Button Bouton; public RawImage Icone; public Text Nom, Etat; public Image Avance; public Infobulle Bulle; public string Nature; }
        sealed class Geste { public Button Bouton; public RawImage[] Icones; public Text[] Textes; public Infobulle Bulle; }

        Func<CelluleDeCarte> selection; Func<string> maison; Func<TerresDeLaCarte> terres; Func<string, Color> couleur; Func<LecturePartie> partie; BoutonDeLaVille ville; Action ouvrirLaGuerre;
        RawImage ecu; Text nom, pays, message, bilan, sansModificateur; Infobulle bulleDuPays, bulleDuGrain;
        readonly (Text valeur, Text legende, Infobulle bulle)[] mesures = new (Text, Text, Infobulle)[3];
        readonly (Image barre, Text valeur)[] grain = new (Image, Text)[2];
        readonly List<Carte> cartes = new List<Carte>();
        readonly (RectTransform cadre, Text nom, Text effet, Infobulle bulle)[] modificateurs = new (RectTransform, Text, Text, Infobulle)[MODIFICATEURS_MAX];
        RectTransform grille, bas; Geste ameliorer, lever, declarer, entrer; Text prix;
        long? cellule; string pour, absence, refus; double prochaine; bool relire;
        Task<(long cellule, string maison, Lecture<ProvinceLue> lue)> vol; Task<RecuIntention> depot;

        // `couleur` : celle que la carte donne à un pays. `ouvrirLaGuerre` : le feuillet où une armée se lève et une guerre se déclare.
        public void Initialiser(Transform toile, string nomDuPanneau, int port, Func<CelluleDeCarte> selection, Func<string> maison, Func<LecturePartie> partie, Func<TerresDeLaCarte> terres, Func<string, Color> couleur,
            BoutonDeLaVille ville, Action ouvrirLaGuerre, Action fermer)
        {
            this.selection = selection; this.maison = maison; this.partie = partie; this.terres = terres; this.couleur = couleur; this.ville = ville; this.ouvrirLaGuerre = ouvrirLaGuerre;
            Lire = (c, m) => { using (var client = new ClientProvince(port, DELAI)) return client.Lire(c, m); };
            Deposer = json => { using (var client = new ClientIntention(port, DELAI)) return client.Deposer(json); };
            Panneau = SocleInterface.Bandeau(toile, nomDuPanneau, X, SocleInterface.HAUT_DES_PANNEAUX, LARGEUR, 880);
            Construire(fermer);
            foreach (var texte in Panneau.GetComponentsInChildren<Text>(true)) texte.supportRichText = false;
            Afficher();
        }

        static Text Ecrit(Transform parent, string nom, float x, float y, float largeur, float hauteur, int taille, string jeton, TextAnchor alignement = TextAnchor.MiddleLeft)
        {
            var t = SocleInterface.Texte(parent, "", x, y, largeur, taille); t.name = nom; t.rectTransform.sizeDelta = new Vector2(largeur, hauteur);
            t.color = SocleInterface.Couleur(jeton); t.alignment = alignement; t.resizeTextForBestFit = true; t.resizeTextMinSize = 11; t.resizeTextMaxSize = taille; return t;
        }
        // Une surface qui porte une infobulle, sans rien dessiner d'elle-même.
        static Infobulle Survol(RectTransform cadre) { var fond = cadre.GetComponent<Image>(); if (fond == null) fond = cadre.gameObject.AddComponent<Image>(); if (fond.sprite == null) fond.color = Color.clear; fond.raycastTarget = true; return cadre.gameObject.AddComponent<Infobulle>(); }
        // Le titre d'une partie ne prend que la gauche de sa ligne : le bilan du grain s'écrit à sa droite.
        static void Section(Transform parent, string titre, float y)
        {
            SocleInterface.Intertitre(parent, titre, BORD, y, DEDANS); var ecrit = parent.GetComponentsInChildren<Text>().Last(t => t.name == "Intertitre").rectTransform; ecrit.sizeDelta = new Vector2(230, ecrit.sizeDelta.y);
        }

        void Construire(Action fermer)
        {
            var tete = SocleInterface.Cadre(Panneau, "En-tête", 4, 4, LARGEUR - 8, ENTETE - 4); SocleInterface.Aplat(tete, SocleInterface.Couleur("pierre"));
            SocleInterface.Aplat(SocleInterface.Cadre(Panneau, "Filet", 4, ENTETE, LARGEUR - 8, 2), SocleInterface.Couleur("or"));
            ecu = SocleInterface.Icone(Panneau, "Cabinet/ecu", 16, 14, 60); ecu.name = "Écu de la province";
            nom = Ecrit(Panneau, PROVINCE, 84, 12, 356, 38, SocleInterface.Titre, "papier"); nom.font = SocleInterface.Police(true);
            pays = Ecrit(Panneau, PAYS, 84, 50, 356, 26, 16, "or"); bulleDuPays = Survol(SocleInterface.Cadre(Panneau, "Ses lieux", 84, 12, 356, 64));
            SocleInterface.Croix(Panneau, fermer, "Ferme le panneau de la province.");
            // Les trois mesures : une icône sur sa pastille sombre, un nombre, ce qu'il compte.
            var icones = new[] { "ModesDeCarte/population", "AlertesEtOrdres/grenier", "ModesDeCarte/relief" }; var noms = new[] { "Habitants", "Réserve", "Relief" };
            for (int i = 0; i < 3; i++)
            {
                var cadre = SocleInterface.Cadre(Panneau, noms[i], BORD + i * 182, 102, 172, 48);
                Pastille(cadre, icones[i], 0, 0, 48);
                mesures[i] = (Ecrit(cadre, "Valeur", 56, 0, 116, 28, 20, "encre"), Ecrit(cadre, "Légende", 56, 28, 116, 20, 14, "secondaire"), Survol(cadre));
            }
            Section(Panneau, "Grain, par jour", 166); bilan = Ecrit(Panneau, "Bilan du grain", BORD + 240, 164, DEDANS - 240, 26, SocleInterface.Corps, "encre", TextAnchor.MiddleRight);
            bulleDuGrain = Survol(SocleInterface.Cadre(Panneau, "Grain de la province", BORD, 164, DEDANS, 90));
            for (int i = 0; i < 2; i++)
            {
                float y = 202 + i * 27; Ecrit(Panneau, "Libellé du grain", BORD, y, 80, 22, 16, "secondaire").text = i == 0 ? "Récolté" : "Mangé";
                SocleInterface.Aplat(SocleInterface.Cadre(Panneau, "Rail", BORD + 84, y + 3, 350, 16), new Color(0, 0, 0, .10f));
                grain[i] = (SocleInterface.Aplat(SocleInterface.Cadre(Panneau, i == 0 ? "Barre du récolté" : "Barre du mangé", BORD + 84, y + 3, 0, 16), SocleInterface.Couleur(i == 0 ? "or" : "cuivre")),
                    Ecrit(Panneau, i == 0 ? "Grain récolté" : "Grain mangé", BORD + 440, y, DEDANS - 440, 22, 16, "encre", TextAnchor.MiddleRight));
            }
            Section(Panneau, "Bâtiments", 270); grille = SocleInterface.Cadre(Panneau, "Bâtiments de la province", BORD, 306, DEDANS, 124);
            Section(Panneau, "Modificateurs", 446); sansModificateur = Ecrit(Panneau, SANS_MODIFICATEUR, BORD, 480, DEDANS, 30, 16, "secondaire"); sansModificateur.text = SANS_MODIFICATEUR;
            for (int i = 0; i < MODIFICATEURS_MAX; i++)
            {
                var cadre = SocleInterface.Cadre(Panneau, "Modificateur " + (i + 1), BORD + i % 2 * 272, 480 + i / 2 * PAS_DES_PLAQUES, 264, HAUTEUR_D_UNE_PLAQUE); var fond = cadre.gameObject.AddComponent<Image>(); fond.color = SocleInterface.Couleur("bois-brule");
                var bulle = cadre.gameObject.AddComponent<Infobulle>();
                modificateurs[i] = (cadre, Ecrit(cadre, "Nom", 10, 2, 244, 22, 15, "papier"), Ecrit(cadre, "Effet", 10, 23, 244, 18, 13, "or"), bulle);
            }
            bas = SocleInterface.Cadre(Panneau, "Gestes de la province", BORD, 640, DEDANS, 200);
            SocleInterface.Aplat(SocleInterface.Cadre(bas, "Filet", 0, 0, DEDANS, 1), SocleInterface.Couleur("metal"));
            ameliorer = Poser(AMELIORER, "Améliorer", 0, 14, 264, 52, "AlertesEtOrdres/chantier", () => Envoyer(ClientProvince.Ameliorer(maison(), cellule.Value)));
            prix = Ecrit(ameliorer.Bouton.transform, "Prix en points", 184, 0, 34, 52, SocleInterface.Corps, "papier", TextAnchor.MiddleRight); var plume = SocleInterface.Icone(ameliorer.Bouton.transform, "BarreDuPays/plume", 222, 11, 30);
            ameliorer.Textes[0].rectTransform.sizeDelta = new Vector2(126, 52); // le prix s'écrit à sa droite
            ameliorer.Icones = ameliorer.Icones.Append(plume).ToArray(); ameliorer.Textes = ameliorer.Textes.Append(prix).ToArray();
            lever = Poser(LEVER, "Lever une armée", 272, 14, 264, 52, "BarreDuPays/hommes", () => ouvrirLaGuerre());
            declarer = Poser(DECLARER, "Déclarer la guerre", 272, 14, 264, 52, "ModesDeCarte/guerres", () => ouvrirLaGuerre());
            entrer = Poser(VILLE, "Entrer dans la ville", 0, 78, DEDANS, 64, "Cabinet/ville", () => ville.Entrer());
            message = Ecrit(Panneau, MESSAGE, BORD, 800, DEDANS, 44, 16, "sang");
        }

        static void Pastille(Transform parent, string icone, float x, float y, float cote)
        {
            var fond = SocleInterface.Cadre(parent, "Pastille", x, y, cote, cote); SocleInterface.Aplat(fond, SocleInterface.Couleur("bois-brule"));
            SocleInterface.Icone(fond, icone, cote * .1f, cote * .1f, cote * .8f);
        }

        Geste Poser(string nom, string libelle, float x, float y, float largeur, float hauteur, string icone, Action action)
        {
            var bouton = SocleInterface.Commande(bas, nom, x, y, action, phrase: libelle + "."); ((RectTransform)bouton.transform).sizeDelta = new Vector2(largeur, hauteur);
            var texte = bouton.GetComponentInChildren<Text>(); texte.text = libelle; texte.alignment = TextAnchor.MiddleLeft; texte.rectTransform.anchoredPosition = new Vector2(hauteur + 4, 0); texte.rectTransform.sizeDelta = new Vector2(largeur - hauteur - 8, hauteur);
            var teintes = bouton.colors; teintes.disabledColor = ETEINT; bouton.colors = teintes;
            return new Geste { Bouton = bouton, Textes = new[] { texte }, Icones = new[] { SocleInterface.Icone(bouton.transform, icone, 8, 5, hauteur - 10) }, Bulle = bouton.GetComponent<Infobulle>() };
        }

        // Un geste possible, ou grisé : il ne répond plus, son icône et son texte s'effacent, et sa phrase dit la raison.
        static void Regler(Geste g, bool visible, string raison, string phrase)
        {
            g.Bouton.gameObject.SetActive(visible); g.Bouton.interactable = raison == null;
            foreach (var i in g.Icones) i.color = new Color(1, 1, 1, raison == null ? 1 : GRISE); foreach (var t in g.Textes) t.color = raison == null ? SocleInterface.Couleur("papier") : SocleInterface.Attenue;
            g.Bulle.phrase = raison == null ? phrase : Phrase(raison) + (phrase == null ? "" : "\n\n" + phrase);
        }
        public static string Phrase(string s) => char.ToUpperInvariant(s[0]) + s.Substring(1) + (s.EndsWith(".") ? "" : ".");

        void Update() { if (Panneau != null) Pas(Time.realtimeSinceStartupAsDouble); }
        void OnDestroy() { vol = null; depot = null; }

        // Reprend ce qui est lu, relit la province gardée à son changement, à celui de la maison du joueur, après un geste, puis à chaque période.
        public void Pas(double maintenant)
        {
            if (depot != null && depot.IsCompleted)
            {
                var recu = depot.IsFaulted ? RecuIntention.Absente(depot.Exception.GetBaseException().Message) : depot.Result; depot = null; relire = true;
                refus = recu.Acceptee ? null : recu.Presente ? "Refusé : " + TexteDuMonde.Absence(recu.Erreur, maison() ?? "?") : "Le monde n'a pas reçu l'ordre.";
            }
            var choisie = selection(); string id = maison();
            if (choisie == null) { cellule = null; Montree = null; absence = null; refus = null; return; }
            bool change = cellule != choisie.CellId || pour != id;
            if (cellule != choisie.CellId) { Montree = null; absence = null; refus = null; }
            cellule = choisie.CellId; pour = id;
            if (vol != null && vol.IsCompleted)
            {
                var fini = vol; vol = null;
                if (fini.IsFaulted) absence = fini.Exception.GetBaseException().Message;
                // Une lecture partie pour une autre province ou une autre maison ne se montre pas : la bonne est déjà demandée.
                else if (fini.Result.cellule == cellule && fini.Result.maison == pour) { if (fini.Result.lue.Presente) { Montree = fini.Result.lue.Donnees; absence = null; } else absence = fini.Result.lue.Absence; }
                else change = true;
            }
            if (vol == null && (change || relire || maintenant >= prochaine))
            {
                relire = false; prochaine = maintenant + PERIODE_S; long c = choisie.CellId; var lire = Lire; vol = Task.Run(() => (c, id, lire(c, id)));
            }
            else if (change) relire = true;
            Afficher();
        }

        // Dépose un geste, un seul à la fois : le même clic répété n'en part pas deux.
        void Envoyer(string json) { if (DepotEnVol || cellule == null || maison() == null) return; refus = null; var deposer = Deposer; depot = Task.Run(() => deposer(json)); Afficher(); }

        void Afficher()
        {
            var p = Montree; var choisie = selection();
            AfficherLEntete(p, choisie);
            AfficherLesMesures(p, choisie); AfficherLeGrain(p); AfficherLesBatiments(p);
            int rangs = AfficherLesModificateurs(p); float y = 480 + rangs * PAS_DES_PLAQUES + 6;
            bas.anchoredPosition = new Vector2(BORD, -y); bool avecVille = AfficherLesGestes(p); y += avecVille ? 152 : 76;
            string dit = refus ?? (absence == null ? null : "Province non lue : " + TexteDuMonde.Absence(absence, cellule?.ToString() ?? "?"));
            message.gameObject.SetActive(dit != null); if (dit != null) { message.text = dit; message.rectTransform.anchoredPosition = new Vector2(BORD, -y); y += 48; }
            Panneau.sizeDelta = new Vector2(LARGEUR, y + 14);
        }

        // Le nom du bourg, l'écu à la couleur de son pays, puis le ou les pays de la province et le seigneur du bourg.
        void AfficherLEntete(ProvinceLue p, CelluleDeCarte choisie)
        {
            var lues = terres(); nom.text = p?.Nom ?? EN_LECTURE;
            string duBourg = lues == null || choisie == null ? null : lues.PaysDuLieu(choisie.CellId, 0);
            ecu.color = duBourg != null ? couleur(duBourg) : SocleInterface.Couleur("papier");
            if (choisie == null || p == null) { pays.text = ""; bulleDuPays.phrase = EN_LECTURE; return; }
            string sesPays = lues == null ? PAYS_EN_LECTURE : string.Join(", ", DossierTerritoire.PaysDeLaProvince(lues, choisie.CellId)); string seigneur = Seigneur(p.Seigneur);
            pays.text = sesPays + " · " + seigneur;
            string Du(LieuDeProvince l) { if (lues == null) return ""; string id = lues.PaysDuLieu(p.CellId, l.Rang); return id == duBourg ? "" : " · " + (id == null ? "sans pays" : lues.NomDuPays(id) ?? "pays sans nom"); }
            string suzerain = duBourg == null ? null : lues.SuzerainDe(duBourg);
            bulleDuPays.phrase = sesPays + (suzerain == null ? "" : "\nVassal de " + lues.NomDuPays(suzerain)) + "\n" + seigneur + "\n\n" + string.Join("\n", p.Lieux.Select(l => l.Nom + " : " + Gens(l.Habitants) + Du(l)));
        }
        // Un seigneur plausible n'est pas une maison de l'histoire : il ne se nomme pas comme elle.
        public static string Seigneur(SeigneurLu s) => s == null ? SANS_SEIGNEUR : s.Sorte == DossierTerritoire.SORTE_PLAUSIBLE || s.Nom == null ? SEIGNEUR_LOCAL
            : s.Sorte == DossierTerritoire.SORTE_GRANDE_MAISON || s.Sorte == DossierTerritoire.SORTE_SEIGNEURIE ? "Maison " + DossierTerritoire.De(s.Nom) : s.Nom;
        // Une masse au kilo près : le centième d'un kilo ne se lit pas sur le grain d'une province.
        public static string Masse(double kg) => TexteDuMonde.Masse(Math.Round(kg, MidpointRounding.AwayFromZero));
        static string Gens(long n) => TexteDuMonde.Nombre(n) + (n > 1 ? " habitants" : " habitant");

        void AfficherLesMesures(ProvinceLue p, CelluleDeCarte choisie)
        {
            void Ecrire(int i, string valeur, string legende, string phrase) { mesures[i].valeur.text = valeur; mesures[i].legende.text = legende; mesures[i].bulle.phrase = phrase; }
            string relief = choisie?.Relief; string releve = relief == null ? RELIEF_NON_SERVI : Phrase(relief.Replace('_', ' ')).TrimEnd('.');
            if (p == null) { Ecrire(0, BarreDuPays.ABSENTE, "habitants", EN_LECTURE); Ecrire(1, BarreDuPays.ABSENTE, "de réserve", EN_LECTURE); Ecrire(2, releve, "", releve + "."); return; }
            Ecrire(0, TexteDuMonde.Nombre(p.Habitants), p.Habitants > 1 ? "habitants" : "habitant", Gens(p.Habitants) + "\nBourg de " + p.Nom + " : " + Gens(p.Lieux.First(l => l.Rang == 0).Habitants) + "\n" + p.Lieux.Count + (p.Lieux.Count > 1 ? " lieux" : " lieu"));
            var jours = p.Grain.ReserveJours;
            Ecrire(1, jours == null ? BarreDuPays.ABSENTE : Duree(jours.Value), "de réserve", Masse(p.Grain.ReserveKg) + " de grain chez les habitants" + (jours == null ? "" : "\nDe quoi manger " + (jours.Value <= 0 ? "moins d'un jour" : TexteDuMonde.Jours((long)Math.Floor(jours.Value)))));
            Ecrire(2, releve, TexteDuMonde.Nombre((long)Math.Round(p.SurfaceKm2)) + " km²", releve + ", " + TexteDuMonde.Nombre((long)Math.Round(p.SurfaceKm2)) + " km².");
        }
        // Une réserve comme on la lit : en jours sous deux mois, en mois au-delà ; une dette ne laisse rien.
        public static string Duree(double jours)
        {
            if (jours < 1) return "Rien"; if (jours < 60) return TexteDuMonde.Jours((long)Math.Floor(jours)); return TexteDuMonde.Nombre((long)Math.Floor(jours / 30)) + " mois";
        }

        // La récolte et le besoin à la même échelle : la plus longue des deux barres remplit son rail.
        void AfficherLeGrain(ProvinceLue p)
        {
            double recolte = p?.Grain.RecolteKg ?? 0, mange = p?.Grain.MangeKg ?? 0, max = Math.Max(recolte, mange); bool mesure = p != null && p.Grain.RecolteKg != null;
            void Barre(int i, double kg) => grain[i].barre.rectTransform.sizeDelta = new Vector2(max <= 0 ? 0 : (float)(350 * kg / max), 16);
            Barre(0, recolte); Barre(1, mange); grain[0].valeur.text = mesure ? Masse(recolte) : BarreDuPays.ABSENTE; grain[1].valeur.text = p != null ? Masse(mange) : BarreDuPays.ABSENTE;
            double reste = recolte - mange; bilan.text = !mesure ? "" : (reste >= 0 ? "+" : "") + Masse(reste); bilan.color = SocleInterface.Couleur(reste >= 0 ? "accord" : "sang");
            if (p == null) { bulleDuGrain.phrase = EN_LECTURE; return; }
            if (!mesure) { bulleDuGrain.phrase = "Rien n'est encore récolté : le temps n'a pas commencé."; return; }
            var g = p.Grain; bulleDuGrain.phrase = "Par jour, en moyenne sur " + TexteDuMonde.Jours(g.Jours) + "\nRécolté : " + Masse(recolte) + "\nMangé : " + Masse(mange) + "\nPris par ses seigneurs : " + Masse(g.PreleveKg ?? 0)
                + "\nReçu des voisines : " + Masse(g.RecuKg ?? 0) + "\nEnvoyé aux voisines : " + Masse(g.EnvoyeKg ?? 0);
        }

        // Une carte par bâtiment que le monde connaît, dans l'ordre servi.
        void AfficherLesBatiments(ProvinceLue p)
        {
            var servis = p?.Batiments ?? new List<BatimentServi>();
            for (int i = cartes.Count; i < servis.Count; i++) cartes.Add(Batir(servis[i], i));
            for (int i = 0; i < cartes.Count; i++)
            {
                var c = cartes[i]; bool servie = i < servis.Count && servis[i].Nature == c.Nature; c.Bouton.gameObject.SetActive(servie); if (!servie) continue;
                var b = servis[i]; string raison = b.Etat != EtatDuBatiment.Absent ? null : b.Refus ?? (b.CoutKg == null ? CHOIX_EN_ATTENTE : null); bool libre = b.Etat == EtatDuBatiment.Absent && raison == null;
                c.Bouton.interactable = libre && !DepotEnVol;
                // Bâti, commandé ou en chantier, il ne se clique plus, mais il n'est pas grisé : seul l'impossible l'est.
                var teintes = c.Bouton.colors; teintes.disabledColor = b.Etat == EtatDuBatiment.Absent && !libre ? ETEINT : SocleInterface.Couleur("fond"); c.Bouton.colors = teintes;
                c.Icone.color = new Color(1, 1, 1, raison == null ? 1 : GRISE); c.Nom.color = raison == null ? SocleInterface.Couleur("papier") : SocleInterface.Attenue;
                c.Etat.text = b.Etat == EtatDuBatiment.Bati ? EN_PLACE : b.Etat == EtatDuBatiment.Commande ? ORDRE_DONNE : b.Etat == EtatDuBatiment.Chantier ? "En chantier" : b.CoutKg is double kg ? Masse(kg) : "";
                c.Etat.color = b.Etat == EtatDuBatiment.Absent ? c.Nom.color : SocleInterface.Couleur("or");
                bool chantier = b.Etat == EtatDuBatiment.Chantier && b.TravailRequis > 0; c.Avance.transform.parent.gameObject.SetActive(chantier); if (chantier) c.Avance.rectTransform.sizeDelta = new Vector2(112f * b.TravailFourni.Value / b.TravailRequis.Value, 6);
                SocleInterface.Enfoncer(c.Bouton, b.Etat == EtatDuBatiment.Bati);
                c.Bulle.phrase = Decrire(b, raison);
            }
        }
        static string Decrire(BatimentServi b, string raison)
        {
            string effets = b.Effets.Count == 0 ? Phrase(b.Dit) : string.Join("\n", b.Effets.Select(e => e.Grandeur + " : " + TexteDuMonde.Pourcentage(e.Valeur)));
            string suite = b.Etat == EtatDuBatiment.Chantier ? "\n\nEn chantier : " + TexteDuMonde.Nombre(b.TravailFourni.Value * 100 / Math.Max(1, b.TravailRequis.Value)) + " % du travail fait."
                : b.Etat == EtatDuBatiment.Commande ? "\n\nLe chantier s'ouvre au prochain jour." : b.CoutKg is double kg ? "\n\nCoûte " + Masse(kg) + " de grain, en " + TexteDuMonde.Jours(b.Jours ?? 0) + "." : "";
            return b.Nom + "\n" + effets + suite + (raison == null ? "" : "\n" + Phrase(raison));
        }
        Carte Batir(BatimentServi b, int rang)
        {
            const float largeur = 128, hauteur = 124; string nature = b.Nature;
            var bouton = SocleInterface.Commande(grille, "Bâtir : " + b.Nom, rang * (largeur + 8), 0, () => Envoyer(ClientProvince.Batir(maison(), cellule.Value, nature)), phrase: b.Nom + " : son effet et son prix.");
            ((RectTransform)bouton.transform).sizeDelta = new Vector2(largeur, hauteur); bouton.GetComponentInChildren<Text>().gameObject.SetActive(false);
            var rail = SocleInterface.Cadre(bouton.transform, "Avancement", 8, hauteur - 12, largeur - 16, 6); SocleInterface.Aplat(rail, SocleInterface.Couleur("metal"));
            var c = new Carte { Bouton = bouton, Nature = nature, Icone = SocleInterface.Icone(bouton.transform, ICONES.TryGetValue(nature, out var chemin) ? chemin : "AlertesEtOrdres/chantier", 34, 8, 60), Bulle = bouton.GetComponent<Infobulle>(),
                Nom = Ecrit(bouton.transform, "Nom", 6, 68, largeur - 12, 22, 16, "papier", TextAnchor.MiddleCenter), Etat = Ecrit(bouton.transform, "État", 6, 89, largeur - 12, 20, 14, "or", TextAnchor.MiddleCenter),
                Avance = SocleInterface.Aplat(SocleInterface.Cadre(rail, "Avance", 0, 0, 0, 6), SocleInterface.Couleur("or")) };
            c.Nom.text = b.Nom; c.Nom.supportRichText = c.Etat.supportRichText = false; return c;
        }

        // Une plaque par modificateur : son nom, et dessous ce qu'il change au bourg, ou autour de lui, arrondi ; le détail est au survol. Rend les rangs occupés.
        int AfficherLesModificateurs(ProvinceLue p)
        {
            var servis = p?.Modificateurs ?? new List<ModificateurDeProvince>(); sansModificateur.gameObject.SetActive(servis.Count == 0);
            bool trop = servis.Count > MODIFICATEURS_MAX; int montres = trop ? MODIFICATEURS_MAX : servis.Count;
            for (int i = 0; i < MODIFICATEURS_MAX; i++)
            {
                var m = modificateurs[i]; m.cadre.gameObject.SetActive(i < montres); if (i >= montres) continue;
                if (trop && i == MODIFICATEURS_MAX - 1) { var reste = servis.Skip(i).ToList(); m.nom.text = "Et " + reste.Count + " autres"; m.effet.text = ""; m.bulle.phrase = string.Join("\n\n", reste.Select(Decrire)); continue; }
                var s = servis[i]; m.nom.text = s.Nom; m.effet.text = string.Join(", ", s.Effets.Select(e => e.Grandeur + " " + PourCent(e.Bourg ?? e.AilleursMax ?? 0))); m.bulle.phrase = Decrire(s);
            }
            return Math.Max(1, (montres + 1) / 2);
        }
        // Un effet arrondi à l'entier, ou au dixième quand il n'atteint pas un pour cent.
        public static string PourCent(double fraction) => TexteDuMonde.Pourcentage(Math.Round(fraction, Math.Abs(fraction) < .01 ? 3 : 2, MidpointRounding.AwayFromZero));
        public static string Decrire(ModificateurDeProvince m)
        {
            string Effet(EffetDeProvince e)
            {
                string autour = e.AilleursMin == null ? null : e.AilleursMin == e.AilleursMax ? TexteDuMonde.Pourcentage(e.AilleursMin.Value) : "de " + TexteDuMonde.Pourcentage(e.AilleursMin.Value) + " à " + TexteDuMonde.Pourcentage(e.AilleursMax.Value);
                if (e.Bourg == null) return e.Grandeur + " : " + autour + " autour du bourg"; string bourg = TexteDuMonde.Pourcentage(e.Bourg.Value);
                return e.Grandeur + " : " + bourg + (autour == null ? " au bourg" : autour == bourg ? "" : " au bourg, " + autour + " autour");
            }
            return m.Nom + " (" + m.Source + ")\n" + string.Join("\n", m.Effets.Select(Effet)) + (m.ResteJours is long j ? "\nEncore " + TexteDuMonde.Jours(j) : "");
        }

        // Rend vrai si la province est celle de la capitale du joueur, dont le bouton mène à la ville.
        bool AfficherLesGestes(ProvinceLue p)
        {
            var a = p?.Amelioration; string attente = p == null ? EN_LECTURE : CHOIX_EN_ATTENTE;
            prix.text = a == null ? "" : Math.Ceiling(a.Cout).ToString("0");
            Regler(ameliorer, true, a == null ? attente : a.Refus, a == null ? null : a.Effet.Grandeur + " : " + TexteDuMonde.Pourcentage(a.Effet.Valeur) + " dans toute la province\nCoûte " + TexteDuMonde.Points(a.Cout) + " de " + a.Reserve + "."
                + (a.Niveau > 0 ? "\nDéjà améliorée " + TexteDuMonde.Nombre(a.Niveau) + " fois." : "") + (a.Commandees > 0 ? "\nUne amélioration est commandée pour demain." : ""));
            if (DepotEnVol) ameliorer.Bouton.interactable = false;
            var lue = partie(); long? siege = lue?.Maison != null && lue.Maison.Presente ? lue.Maison.Donnees.Siege.CellId : (long?)null; bool capitale = p != null && maison() != null && siege == p.CellId;
            bool dehors = p?.Declaration != null; var levee = lue?.Ordres != null && lue.Ordres.Presente ? lue.Ordres.Donnees.Levee : null;
            Regler(lever, !dehors, maison() == null ? attente : !capitale ? LA_CAPITALE_SEULE : levee == null ? EN_LECTURE : levee.Refus == null ? null : GestesDesJauges.Raison(levee.Refus, maison()), levee == null || !capitale ? null : TexteDuMonde.Nombre(levee.Lieux.Sum(l => l.HommesMax)) + " hommes peuvent partir.");
            Regler(declarer, dehors, p?.Declaration?.Refus == null ? null : GestesDesJauges.Raison(p.Declaration.Refus, maison()), p?.Declaration == null ? EN_LECTURE : p.Declaration.Raison);
            Regler(entrer, capitale, ville.Actif ? null : ville.Phrase ?? EN_LECTURE, ville.Actif ? ville.Phrase : null);
            return capitale;
        }
    }
}
