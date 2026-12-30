using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Le bandeau du haut : les armes du pays, ou un écu uni à la couleur que la carte lui donne, son nom, puis ce qu'il possède, une icône et un nombre par cellule, en
    // trois groupes : son trésor, son grain, ses hommes et ses habitants ; ses trois jauges ; ses trois réserves de points. D'où vient chaque nombre se lit au survol, et un clic mène à
    // la page qui le détaille. Une valeur que le monde ne sert pas s'écrit « — ». Le même bandeau sert la carte et la ville.
    public sealed class BandeauDuMonde
    {
        public const string NOM = "Bandeau du monde", PAYS = "Pays du joueur", ECU = "Écu du pays", LECTURE = "Lecture du monde…", PANNE = "Le monde ne répond pas";
        public const float HAUTEUR = 44, X_DES_CELLULES = 196;
        const float LARGEUR_DE_L_ECU = 48, ICONE = 26, ENTRE_GROUPES = 14, X_DU_NOM = 74, NOM_AU_PLUS = 260;
        const string TRESOR = "Trésor", FLORINS = "florins"; // sa cellule, et sa rangée dans la page que le monde écrit pour le bandeau
        // Chaque cellule : son nom, son icône, sa largeur, la page qu'elle ouvre et son onglet. Un filet sépare les groupes.
        static readonly (string nom, string icone, float largeur, string page, string onglet)[][] GROUPES =
        {
            new[] { (TRESOR, "BarreDuPays/tresor", 132f, PagesDuPays.ECONOMIE, PagesDuPays.TRESOR), ("Grain", "BarreDuPays/grain", 148f, PagesDuPays.ECONOMIE, PagesDuPays.RESERVES), ("Hommes", "BarreDuPays/hommes", 96f, PagesDuPays.ARMEES, null), ("Habitants", "ModesDeCarte/population", 108f, PagesDuPays.TERRES, (string)null) },
            new[] { ("Concorde", "BarreDuPays/concorde", 62f, PagesDuPays.PAYS, (string)null), ("Renom", "BarreDuPays/renom", 62f, PagesDuPays.PAYS, null), ("Droit", "BarreDuPays/droit", 66f, PagesDuPays.PAYS, null) },
            new[] { ("Plume", "BarreDuPays/plume", 80f, PagesDuPays.PAYS, (string)null), ("Sceau", "BarreDuPays/sceau", 80f, PagesDuPays.PAYS, null), ("Épée", "BarreDuPays/epee", 84f, PagesDuPays.PAYS, null) },
        };
        public static IEnumerable<string> CELLULES => GROUPES.SelectMany(g => g.Select(c => c.nom));

        sealed class Cellule { public Text Valeur, Tendance; public float Largeur; }

        public readonly RectTransform Cadre; public readonly RawImage Ecu;
        readonly EtatDuPays etat; readonly MainDuJoueur main; readonly Text nom; readonly RectTransform pays; readonly List<(RectTransform cadre, float fin)> rangs = new List<(RectTransform, float)>(); (string nom, float large, float echelle) range; readonly Dictionary<string, Cellule> cellules = new Dictionary<string, Cellule>(); readonly RectTransform groupes;
        int version = -1; string dit;

        // Ce qu'une cellule écrit, pour un test ou une capture.
        public string Valeur(string cellule) => cellules[cellule].Valeur.text;
        public string Tendance(string cellule) => cellules[cellule].Tendance.text;
        public string NomEcrit => nom.text;

        public BandeauDuMonde(Transform toile, EtatDuPays etat, MainDuJoueur main)
        {
            this.etat = etat; this.main = main; Cadre = SocleInterface.Cadre(toile, NOM, 0, 0, 0, HAUTEUR); Cadre.anchorMin = new Vector2(0, 1); Cadre.anchorMax = Vector2.one; Cadre.sizeDelta = new Vector2(0, HAUTEUR); Pieces.Habiller(Cadre, Plaque.Bandeau, true);
            pays = SocleInterface.Cadre(Cadre, PAYS, 0, 0, X_DES_CELLULES - 8, HAUTEUR); Bouton(pays, () => main.Ouvrir(PagesDuPays.PAYS)).lire = DuPays;
            Ecu = SocleInterface.Cadre(pays, ECU, 12, 3, LARGEUR_DE_L_ECU, LARGEUR_DE_L_ECU * Blasons.PROPORTION).gameObject.AddComponent<RawImage>(); Ecu.raycastTarget = false; nom = Pieces.Ecrire(Cadre, "Nom", LECTURE, X_DU_NOM, 0, NOM_AU_PLUS, HAUTEUR, 20, Ton.Titre, serif: true);
            groupes = Pieces.Couvrir(Cadre, "Ressources", X_DES_CELLULES); float x = 0;
            for (int g = 0; g < GROUPES.Length; g++)
            {
                var groupe = SocleInterface.Cadre(groupes, "Groupe " + (g + 1), 0, 0, 0, HAUTEUR); if (g > 0) { var filet = SocleInterface.Cadre(groupe, "Filet", x - 1, 10, 1, HAUTEUR - 20).gameObject.AddComponent<Image>(); filet.color = SocleInterface.Couleur("trait"); filet.raycastTarget = false; x += ENTRE_GROUPES; }
                foreach (var (titre, icone, largeur, page, onglet) in GROUPES[g])
                {
                    string cle = titre; var cadre = SocleInterface.Cadre(groupe, titre, x, 0, largeur, HAUTEUR); Bouton(cadre, () => main.Ouvrir(page, onglet)).lire = () => Dire(cle);
                    SocleInterface.Icone(cadre, icone, 2, (HAUTEUR - ICONE) / 2, ICONE);
                    cellules[titre] = new Cellule { Largeur = largeur, Valeur = Pieces.Ecrire(cadre, "Valeur", "", ICONE + 8, 0, largeur - ICONE - 8, HAUTEUR, Pieces.VALEUR), Tendance = Pieces.Ecrire(cadre, "Tendance", "", 0, 1, 0, HAUTEUR, Pieces.PETIT, Ton.Sourd) }; x += largeur;
                }
                rangs.Add((groupe, x));
            }
            Afficher(null);
        }

        // Une surface claire au survol, qui porte une infobulle et mène à une page.
        static Infobulle Bouton(RectTransform cadre, Action clic)
        {
            var fond = cadre.gameObject.AddComponent<Image>(); fond.color = Color.white; var b = cadre.gameObject.AddComponent<Button>(); b.targetGraphic = fond; b.navigation = new Navigation { mode = Navigation.Mode.None }; b.onClick.AddListener(() => clic());
            var nu = new Color(1, 1, 1, 0); b.colors = new ColorBlock { normalColor = nu, selectedColor = nu, highlightedColor = SocleInterface.Voile(.12f), pressedColor = SocleInterface.Voile(.24f), disabledColor = nu, colorMultiplier = 1, fadeDuration = 0 }; return cadre.gameObject.AddComponent<Infobulle>();
        }

        // `choisi` : le pays que le joueur vient de prendre, nommé tant que le monde n'a pas servi sa maison.
        public void Afficher(Color? couleur, string choisi = null)
        {
            // Tant qu'aucun pays n'est pris, le bandeau ne dit que la lecture du monde. Un monde muet le dit à la place du pays : les nombres d'avant ne se montrent plus.
            var armes = Blasons.De(etat.Armes, etat.Couronne, couleur ?? SocleInterface.Couleur("papier")); if (Ecu.texture != armes) Ecu.texture = armes; bool panne = etat.Panne != null; string titre = panne ? PANNE : etat.Nom ?? choisi ?? (etat.Date == null ? LECTURE : ""); if (dit != titre) { dit = titre; Pieces.Couper(nom, titre, NOM_AU_PLUS); nom.color = Pieces.Couleur(panne ? Ton.Mauvais : Ton.Titre); } if (pays.gameObject.activeSelf != titre.Length > 0) pays.gameObject.SetActive(titre.Length > 0); Ranger();
            bool maison = etat.Maison != null && !panne; if (groupes.gameObject.activeSelf != maison) groupes.gameObject.SetActive(maison); if (version == etat.Version) return; version = etat.Version; if (!maison) return;
            var florins = Florins; Ecrire(TRESOR, florins?.Cases[0].Texte, florins?.Cases.ElementAtOrDefault(1)?.Texte, florins?.Cases.ElementAtOrDefault(1) is CaseServie mois ? DessinServi.De(mois.Ton) : Ton.Sourd);
            var flux = etat.Comptes?.Flux; Ecrire("Grain", etat.Grenier is double kg ? MotsDuPays.Masse(kg) : null, flux == null ? null : Reste(flux) is double r && Math.Round(r) != 0 ? MotsDuPays.Flux(r) : null, flux == null ? Ton.Sourd : MotsDuPays.TonDuFlux(Reste(flux)));
            Ecrire("Hommes", Levables is long h ? TexteDuMonde.Nombre(h) : null); Ecrire("Habitants", etat.Terres == null ? null : TexteDuMonde.Nombre(etat.Terres.Habitants));
            for (int i = 0; i < MotsDuPays.JAUGES.Length; i++) { var j = Jauge(i); Ecrire(CELLULE_DES_JAUGES[i], j == null ? null : MotsDuPays.Entier(j.Valeur)); var p = Point(i); Ecrire(CELLULE_DES_POINTS[i], p == null ? null : MotsDuPays.Entier(p.Valeur), p?.ParMois is double m ? MotsDuPays.Signe(m) : null); }
        }
        // Le nom prend la place qu'il lui faut, et les groupes se rangent après lui ; celui que le bloc du temps recouvrirait ne se montre pas.
        void Ranger()
        {
            float large = Cadre.rect.width; var place = (nom.text, large, Cadre.lossyScale.x); if (range == place) return; range = place; float x = Mathf.Max(X_DES_CELLULES, X_DU_NOM + Mathf.Ceil(nom.preferredWidth) + 18); pays.sizeDelta = new Vector2(x - 8, HAUTEUR); groupes.offsetMin = new Vector2(x, groupes.offsetMin.y);
            foreach (var (cadre, fin) in rangs) cadre.gameObject.SetActive(large <= 0 || x + fin <= large - BlocDuTemps.LARGEUR);
        }
        static readonly string[] CELLULE_DES_JAUGES = GROUPES[1].Select(c => c.nom).ToArray(), CELLULE_DES_POINTS = GROUPES[2].Select(c => c.nom).ToArray();
        JaugeLue Jauge(int i) => etat.Pays != null && etat.Pays.Jauges.TryGetValue(MotsDuPays.JAUGES[i], out var j) ? j : null;
        PointsLus Point(int i) => etat.Pays != null && etat.Pays.Points.TryGetValue(MotsDuPays.POINTS[i], out var p) ? p : null;
        long? Levables => etat.Ordres?.Levee.Lieux.Sum(l => l.HommesMax);
        // Ce que le pays a dans ses coffres, tel que le monde l'écrit.
        RangeeServie Florins => main.Page(PageServie.BANDEAU, null) is Lecture<PageServie> lue && lue.Presente ? lue.Donnees.Rangee(FLORINS) : null;
        // Ce que trente jours ont changé au grenier : ce qui y est entré, moins ce qui en est parti.
        internal static double Reste(FluxDeMaison f) => f.PreleveKg + f.RecuKg - f.DuEnvoyeKg - f.MangeEnRouteKg - f.RenduKg - (f.SalairesPayesKg ?? 0);

        void Ecrire(string cellule, string valeur, string tendance = null, Ton ton = Ton.Sourd)
        {
            var c = cellules[cellule]; string texte = valeur ?? MotsDuPays.ABSENTE; if (c.Valeur.text != texte) c.Valeur.text = texte; if (c.Tendance.text != (tendance ?? "")) c.Tendance.text = tendance ?? ""; c.Tendance.color = Pieces.Couleur(ton);
            // La tendance suit sa valeur, et se tait si la cellule ne la contient pas.
            float debut = ICONE + 8 + Mathf.Ceil(c.Valeur.preferredWidth) + 5; c.Tendance.rectTransform.anchoredPosition = new Vector2(debut, -1); bool tient = tendance != null && debut + c.Tendance.preferredWidth <= c.Largeur + 6; if (c.Tendance.enabled != tient) c.Tendance.enabled = tient;
        }

        Bulle DuPays()
        {
            if (etat.Panne != null) return new Bulle(PANNE, TexteDuMonde.Absence(etat.Panne)); if (etat.Maison == null) return new Bulle(etat.Nom ?? LECTURE);
            var b = new Bulle(etat.Nom, null, "F1"); var t = etat.Terres; if (t == null) return b;
            b.Ligne("Suzerain", etat.Suzerain?.Nom ?? "aucun").Ligne("Vassaux", TexteDuMonde.Nombre(t.Vassaux.Count)).Ligne("Lieux", TexteDuMonde.Nombre(t.NombreDeLieux)).Ligne("Habitants", TexteDuMonde.Nombre(t.Habitants)); return b;
        }

        Bulle Dire(string cellule)
        {
            if (cellule == TRESOR) return Florins is RangeeServie florins ? DessinServi.De(florins.Bulle) : new Bulle(TRESOR).Ligne(MotsDuPays.EN_LECTURE, null, Ton.Sourd); if (cellule == "Grain") return DuGrain(etat); if (cellule == "Hommes") return DesHommes(); if (cellule == "Habitants") return DesHabitants();
            int j = Array.IndexOf(CELLULE_DES_JAUGES, cellule); return j >= 0 ? DeLaJauge(etat, MotsDuPays.JAUGES[j]) : DesPoints(etat, MotsDuPays.POINTS[Array.IndexOf(CELLULE_DES_POINTS, cellule)]);
        }

        public static Bulle DuGrain(EtatDuPays etat)
        {
            var b = new Bulle("Grain du pays", null, "F2"); if (etat.Comptes == null || etat.Grenier == null) return b.Ligne(MotsDuPays.EN_LECTURE, null, Ton.Sourd); var f = etat.Comptes.Flux;
            b.Ligne("Au grenier", MotsDuPays.Masse(etat.Grenier.Value), Ton.Titre).Ligne("En trente jours"); void Flux(string libelle, double kg) { if (Math.Round(kg) != 0) b.Ligne(libelle, MotsDuPays.Flux(kg), MotsDuPays.TonDuFlux(kg)); }
            Flux("Prélevé sur vos terres", f.PreleveKg); Flux("Reçu des vassaux", f.RecuKg); Flux("Dû au suzerain", -f.DuEnvoyeKg); Flux("Mangé en route", -f.MangeEnRouteKg); Flux("Rendu aux terres", -f.RenduKg); Flux("Salaires", -(f.SalairesPayesKg ?? 0));
            if (b.Lignes.Count == 2) b.Ligne("Rien n'a bougé", null, Ton.Sourd); if (etat.Comptes.Part is double p) b.Ligne("Part prélevée", MotsDuPays.Part(p)); return b;
        }
        Bulle DesHommes()
        {
            var b = new Bulle("Hommes", null, "F4"); if (etat.Ordres == null) return b.Ligne(MotsDuPays.EN_LECTURE, null, Ton.Sourd);
            b.Ligne("À lever", TexteDuMonde.Nombre(Levables.Value), Ton.Titre).Ligne("Sous les armes", TexteDuMonde.Nombre(etat.Ordres.Armees.Sum(a => a.Hommes))); return b.Non(MotsDuPays.Raison(etat.Ordres.Levee.Refus, etat.Maison));
        }
        Bulle DesHabitants()
        {
            var b = new Bulle("Habitants", null, "F3"); var t = etat.Terres; if (t == null) return b.Ligne(MotsDuPays.EN_LECTURE, null, Ton.Sourd);
            b.Ligne("Chez vous", TexteDuMonde.Nombre(t.HabitantsPropres)).Ligne("Chez vos vassaux", TexteDuMonde.Nombre(t.Habitants - t.HabitantsPropres)); if (etat.Comptes != null && etat.Comptes.Flux.ArrivesPersonnes + etat.Comptes.Flux.PartisPersonnes > 0) b.Ligne("Arrivés en trente jours", "+" + TexteDuMonde.Nombre(etat.Comptes.Flux.ArrivesPersonnes), Ton.Bon).Ligne("Partis en trente jours", "−" + TexteDuMonde.Nombre(etat.Comptes.Flux.PartisPersonnes), Ton.Mauvais); return b;
        }
        public static Bulle DeLaJauge(EtatDuPays etat, string cle)
        {
            if (etat.Pays == null || !etat.Pays.Jauges.TryGetValue(cle, out var j)) return new Bulle(MotsDuPays.Phrase(cle).TrimEnd('.')).Ligne(MotsDuPays.EN_LECTURE, null, Ton.Sourd);
            var b = new Bulle(j.Nom, MotsDuPays.Phrase(j.Dit)).Ligne("Aujourd'hui", MotsDuPays.Entier(j.Valeur), Ton.Titre).Ligne("Bornes", MotsDuPays.Entier(j.Minimum) + " à " + MotsDuPays.Entier(j.Maximum), Ton.Sourd);
            foreach (var p in etat.Pays.Poses.Where(p => p.Jauge == cle)) b.Ligne(p.NomDeLaGrandeur, MotsDuPays.PourCent(p.Valeur), MotsDuPays.TonDuModificateur(p.Grandeur, p.Valeur)); return b;
        }
        public static Bulle DesPoints(EtatDuPays etat, string cle)
        {
            if (etat.Pays == null || !etat.Pays.Points.TryGetValue(cle, out var p)) return new Bulle(MotsDuPays.Phrase(cle).TrimEnd('.')).Ligne(MotsDuPays.EN_LECTURE, null, Ton.Sourd);
            var b = new Bulle(p.Nom, "Points pour " + p.Dit + ".").Ligne("En réserve", MotsDuPays.Entier(p.Valeur), Ton.Titre).Ligne("Plafond", MotsDuPays.Entier(p.Plafond), Ton.Sourd);
            if (p.ParMois is double m) b.Ligne("Par mois", MotsDuPays.Signe(m), Ton.Bon); if (etat.Pays.Competences != null && etat.Pays.Competences.TryGetValue(p.Domaine, out long n)) b.Ligne(MotsDuPays.Phrase(p.Domaine).TrimEnd('.') + " du chef", TexteDuMonde.Nombre(n)); else if (etat.Pays.SansChef != null) b.Ligne("Chef non connu", null, Ton.Sourd); return b;
        }
    }
}
