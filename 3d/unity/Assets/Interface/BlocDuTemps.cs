using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // L'horloge telle que le bloc du temps la montre et la règle : celle de la carte, ou celle de la ville.
    public sealed class ReglageDuTemps
    {
        // La date et la vitesse servies ; nulles tant qu'aucune horloge ne l'est.
        public Func<DateDuMonde?> Date = () => null; public Func<double?> JoursParSeconde = () => null;
        // La bataille qui arrête les jours du monde, telle que l'horloge l'annonce ; nulle quand rien ne le retient.
        public Func<long?> Bataille = () => null;
        // Pourquoi le temps ne se règle pas ; nul : il se règle.
        public Func<string> Refus = () => null; public Action Basculer = () => { }; public Action<double> Regler = _ => { };
        // Les cinq vitesses que montre le bloc, de la plus lente à la plus rapide, en jours par seconde.
        public IReadOnlyList<double> Vitesses = HorlogeDeCarte.PALIERS.Skip(1).ToArray();
    }

    // Une échéance du pays sur la frise de l'année : dans combien de jours, ce qui arrive, et ce que fait un clic.
    public sealed class Echeance { public string Icone, Dit; public long Jours; public Action Clic; public Ton Ton = Ton.Normal; }

    // En haut à droite : la saison et la date, le temps qu'il fait, la pause et la vitesse ; puis la frise de l'année, ses douze mois teintés
    // par leur saison, ce qui en est passé assombri, le jour courant, et les échéances du pays à leur jour. Tout vient du monde : la saison, le ciel et les
    // mois sont ceux de la terre du siège. Tant qu'une bataille retient les jours, elle prend la place de la pause et des vitesses.
    public sealed class BlocDuTemps
    {
        public const string NOM = "Temps du monde", DATE = "Date du monde", PAUSE = "Pause / Reprendre", FRISE = "Frise de l'année", BATAILLE = "Bataille en attente";
        public const float LARGEUR = 536, HAUTEUR = 80;
        const float X = 10, LARGEUR_DE_LA_FRISE = 516, Y_DE_LA_FRISE = 46, HAUTEUR_DE_LA_FRISE = 14, REPERE = 16, PAUSE_LARGE = 34, REGLAGES = 126; const int JOURS = 365;
        static readonly string[] INITIALES = { "J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D" };

        public readonly RectTransform Cadre; public readonly BoutonIcone Pause; public readonly RectTransform Droite;
        readonly EtatDuPays etat; readonly ReglageDuTemps temps; readonly Text date, degres; readonly RawImage saison, ciel; readonly Image[] pointes = new Image[VITESSES.Length]; readonly Image passe; readonly RectTransform jour, frise;
        readonly Image[] mois = new Image[12]; readonly Text[] initiales = new Text[12]; readonly List<(RectTransform cadre, RawImage icone, Infobulle bulle, Button clic)> reperes = new List<(RectTransform, RawImage, Infobulle, Button)>();
        string saisonMontree, cielMontre; int version = -1, dite = -1; long? retenue; double? vitesse = -1; DateDuMonde? montree; List<Echeance> echeances = new List<Echeance>();

        // La bataille qui retient les jours, et ce qui y mène.
        public Func<long?> Attend = () => null; public Action<long> Mener = _ => { };
        public string DateEcrite => date.text;
        public IReadOnlyList<Echeance> Echeances => echeances;

        public BlocDuTemps(Transform toile, EtatDuPays etat, ReglageDuTemps temps)
        {
            this.etat = etat; this.temps = temps; Cadre = Pieces.Panneau(toile, NOM, Pieces.HAUT_DROITE, 0, 0, LARGEUR, HAUTEUR, Plaque.Entete);
            saison = Signe("Saison", X, 9, 26, DeLaSaison); date = Pieces.Ecrire(Cadre, DATE, "", 42, 9, 174, 26, Pieces.TITRE, Ton.Titre, serif: true); ciel = Signe("Temps qu'il fait", 224, 9, 26, DuCiel); degres = Pieces.Ecrire(Cadre, "Température", "", 254, 9, 50, 26, Pieces.CORPS, Ton.Sourd);
            Pause = new BoutonIcone(Cadre, PAUSE_LARGE, 32, 20).Placer(308, 6);
            for (int i = 0; i < pointes.Length; i++)
            {
                double palier = temps.Vitesses[i]; string nom = "Vitesse " + VITESSES[i]; var cadre = SocleInterface.Cadre(Cadre, "Vitesse " + (i + 1), 349 + 17 * i, 6, 17, 32); var surface = cadre.gameObject.AddComponent<Image>(); surface.color = Color.clear; var b = cadre.gameObject.AddComponent<Button>(); b.transition = Selectable.Transition.None; b.navigation = new Navigation { mode = Navigation.Mode.None }; b.onClick.AddListener(() => { if (temps.Refus() == null) temps.Regler(palier); });
                pointes[i] = Pieces.Habiller(SocleInterface.Cadre(cadre, "Pointe", 1, 6, 14, 20), Plaque.Pointe); pointes[i].type = Image.Type.Simple;
                cadre.gameObject.AddComponent<Infobulle>().lire = () => new Bulle(nom, JoursParSeconde(palier) + ".", "+ et −").Non(temps.Refus());
            }
            Droite = SocleInterface.Cadre(Cadre, "Réglages", 452, 6, 76, 32);
            frise = SocleInterface.Cadre(Cadre, FRISE, X, Y_DE_LA_FRISE, LARGEUR_DE_LA_FRISE, HAUTEUR_DE_LA_FRISE);
            for (int m = 0; m < 12; m++)
            {
                int rang = m; var c = SocleInterface.Cadre(frise, "Mois " + (m + 1), 0, 0, 10, HAUTEUR_DE_LA_FRISE); mois[m] = Pieces.Habiller(c, Plaque.Degrade, true); initiales[m] = Pieces.Ecrire(c, "Initiale", INITIALES[m], 0, 0, 10, HAUTEUR_DE_LA_FRISE, 10, Ton.Titre, TextAnchor.MiddleCenter); c.gameObject.AddComponent<Infobulle>().lire = () => DuMois(rang);
            }
            passe = SocleInterface.Cadre(frise, "Passé", 0, 0, 0, HAUTEUR_DE_LA_FRISE).gameObject.AddComponent<Image>(); passe.raycastTarget = false; var ombre = SocleInterface.Couleur("creux"); ombre.a = .55f; passe.color = ombre;
            jour = SocleInterface.Cadre(frise, "Jour", 0, -4, 9, 22); Pieces.Habiller(jour, Plaque.Jour).type = Image.Type.Simple;
            Cadre.gameObject.SetActive(true); Afficher();
        }

        static readonly string[] VITESSES = { "lente", "tranquille", "ordinaire", "rapide", "la plus rapide" };
        // « 5 jours par seconde » ; plus lent qu'un jour par seconde, « 1 jour en 10 secondes ».
        static string JoursParSeconde(double v) => v >= 1 ? TexteDuMonde.Jours((long)Math.Round(v)) + " par seconde" : TexteDuMonde.Jours(1) + " en " + TexteDuMonde.Nombre((long)Math.Round(1 / v)) + " secondes";

        RawImage Signe(string nom, float x, float y, float cote, Func<Bulle> lire)
        {
            var cadre = SocleInterface.Cadre(Cadre, nom, x, y, cote, cote); var icone = cadre.gameObject.AddComponent<RawImage>(); icone.raycastTarget = true; cadre.gameObject.AddComponent<Infobulle>().lire = lire; return icone;
        }

        // À chaque image : la date et la vitesse suivent l'horloge servie ; la saison, le ciel et la frise suivent la lecture du pays.
        public void Afficher()
        {
            var lue = temps.Date() ?? etat.Date; if (lue != null && (montree == null || montree.Value.Annee != lue.Value.Annee || montree.Value.JourDeLAnnee != lue.Value.JourDeLAnnee)) { montree = lue; date.text = TexteDuMonde.Date(lue.Value); Placer(); }
            double? v = temps.JoursParSeconde(); string refus = temps.Refus(); long? attend = Attend(); if (v != vitesse || attend != retenue || (attend == null ? Pause.Geste?.Refus != refus : dite != etat.Version)) { vitesse = v; retenue = attend; dite = etat.Version; Allumer(refus); }
            if (version == etat.Version) return; version = etat.Version; var t = etat.Temps; saison.enabled = ciel.enabled = t != null; degres.text = t == null ? "" : Degres(t.TemperatureC);
            if (t != null) { if (saisonMontree != t.Saison) { saisonMontree = t.Saison; saison.texture = SocleInterface.Planche(MotsDuPays.IconeDuTemps(t.Saison)); } if (cielMontre != t.Ciel) { cielMontre = t.Ciel; ciel.texture = SocleInterface.Planche(MotsDuPays.IconeDuTemps(t.Ciel)); } }
            for (int m = 0; m < 12; m++)
            {
                float debut, fin; if (t != null) { debut = t.Mois[m].Premier - 1; fin = t.Mois[m].Dernier; } else { debut = JOURS / 12f * m; fin = JOURS / 12f * (m + 1); }
                var c = mois[m].rectTransform; c.anchoredPosition = new Vector2(Position(debut), 0); c.sizeDelta = new Vector2(Position(fin) - Position(debut) - 1, HAUTEUR_DE_LA_FRISE); initiales[m].rectTransform.sizeDelta = c.sizeDelta; mois[m].color = SocleInterface.Couleur(t == null ? "trait" : t.Mois[m].Saison);
            }
        }
        // Les jours d'une date du monde à une autre : toutes ses années ont la même longueur.
        public static long Entre(DateDuMonde de, DateDuMonde a) => (a.Annee - de.Annee) * JOURS + a.JourDeLAnnee - de.JourDeLAnnee;
        static string Degres(double c) => MotsDuPays.Signe(Math.Round(c)).TrimStart('+') + " °C";
        static float Position(double jours) => (float)(jours / JOURS * LARGEUR_DE_LA_FRISE);

        void Allumer(string refus)
        {
            for (int i = 0; i < pointes.Length; i++) { var cadre = pointes[i].transform.parent.gameObject; if (cadre.activeSelf != (retenue == null)) cadre.SetActive(retenue == null); } Pause.Cadre.sizeDelta = new Vector2(retenue == null ? PAUSE_LARGE : REGLAGES, 32); if (retenue is long id) { Pause.Regler(new Geste(BATAILLE, "AlertesEtOrdres/bataille", () => Mener(id), DeLaBataille(etat.Bataille(id))).Avec("Bataille").Grave()); return; }
            bool court = vitesse > 0; Pause.Regler(new Geste(PAUSE, court ? "AlertesEtOrdres/pause" : "AlertesEtOrdres/vitesse", () => temps.Basculer(), new Bulle(court ? "Arrêter le temps" : "Lancer le temps", vitesse == null ? MotsDuPays.EN_LECTURE : court ? JoursParSeconde(vitesse.Value) + "." : "Le monde est en pause.", "Espace")).Si(refus).Grave(!court));
            for (int i = 0; i < pointes.Length; i++) pointes[i].color = SocleInterface.Couleur(vitesse > 0 && vitesse >= temps.Vitesses[i] - 1e-9 ? "or-clair" : "trait");
        }

        Bulle DeLaBataille(EngagementLu b)
        {
            return b == null ? new Bulle("Bataille", "Le monde attend qu'elle soit livrée.", "Espace") : MotsDeLaGuerre.DeLaBataille(etat, b, "Espace");
        }

        void Placer() { float x = Position(montree.Value.JourDeLAnnee - 1); passe.rectTransform.sizeDelta = new Vector2(x, HAUTEUR_DE_LA_FRISE); jour.anchoredPosition = new Vector2(x - 4.5f, 4); Marquer(echeances); }

        // Les échéances de l'année qui court : chacune à son jour, sous la frise. Deux échéances trop proches se rangent côte à côte ; celles de l'an
        // prochain ne tiennent pas sur la frise.
        public void Marquer(IEnumerable<Echeance> prochaines)
        {
            echeances = prochaines.Where(e => e.Jours >= 0).OrderBy(e => e.Jours).ToList(); int n = 0; float libre = -REPERE; if (montree != null)
                foreach (var e in echeances)
                {
                    double la = montree.Value.JourDeLAnnee - 1 + e.Jours; if (la > JOURS) break; float x = Mathf.Max(Position(la) - REPERE / 2, libre); if (x > LARGEUR_DE_LA_FRISE - REPERE / 2) break; libre = x + REPERE; var r = Repere(n++);
                    r.cadre.anchoredPosition = new Vector2(x, -HAUTEUR_DE_LA_FRISE - 1); r.icone.texture = SocleInterface.Planche(e.Icone); r.bulle.contenu = new Bulle(e.Dit, "Dans " + TexteDuMonde.Jours(e.Jours) + "."); r.clic.onClick.RemoveAllListeners(); if (e.Clic != null) r.clic.onClick.AddListener(() => e.Clic());
                }
            for (int i = 0; i < reperes.Count; i++) reperes[i].cadre.gameObject.SetActive(i < n);
        }
        (RectTransform cadre, RawImage icone, Infobulle bulle, Button clic) Repere(int i)
        {
            while (reperes.Count <= i) { var c = SocleInterface.Cadre(frise, "Échéance", 0, 0, REPERE, REPERE); var icone = c.gameObject.AddComponent<RawImage>(); var b = c.gameObject.AddComponent<Button>(); b.transition = Selectable.Transition.None; b.navigation = new Navigation { mode = Navigation.Mode.None }; reperes.Add((c, icone, c.gameObject.AddComponent<Infobulle>(), b)); }
            return reperes[i];
        }

        Bulle DeLaSaison() { var t = etat.Temps; return t == null ? null : new Bulle(t.NomDeLaSaison).Ligne("Jour clair", Heures(t.HeuresDeJour)).Ligne("Récolte de la saison", MotsDuPays.PourCent(t.Recolte - 1), t.Recolte >= 1 ? Ton.Bon : Ton.Mauvais); }
        Bulle DuCiel() { var t = etat.Temps; return t == null ? null : new Bulle(t.NomDuCiel).Ligne("À " + etat.NomDuLieu(t.CellId), Degres(t.TemperatureC)); }
        static string Heures(double h) { int minutes = (int)Math.Round(h * 60); return minutes / 60 + " h " + (minutes % 60).ToString("00"); }

        Bulle DuMois(int m)
        {
            var t = etat.Temps; if (t == null) return null; var x = t.Mois[m]; string nom = MotsDuPays.Date(new DateDuMonde(1, x.Premier)); nom = nom.Substring(nom.IndexOf(' ') + 1); var b = new Bulle(MotsDuPays.Phrase(nom).TrimEnd('.'), NomDeLaSaison(x.Saison)).Ligne("Température", Degres(x.TemperatureC)).Ligne("Récolte", MotsDuPays.PourCent(x.Recolte - 1), x.Recolte >= 1 ? Ton.Bon : Ton.Mauvais);
            if (montree != null) foreach (var e in echeances) { double la = montree.Value.JourDeLAnnee + e.Jours; if (la >= x.Premier && la <= x.Dernier) b.Ligne(e.Dit, TexteDuMonde.Jours(e.Jours), e.Ton); } return b;
        }
        static string NomDeLaSaison(string cle) => cle == "ete" ? "Été" : MotsDuPays.Phrase(cle).TrimEnd('.');
    }
}
