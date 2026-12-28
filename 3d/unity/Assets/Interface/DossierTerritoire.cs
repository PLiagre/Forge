using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Pont;

namespace Forge.Interface
{
    // Les mots d'une terre, que l'infobulle de la carte et la page de la province écrivent pareil : le pays du lieu, d'après `/terres`,
    // puis ce lieu, sa province et son seigneur, d'après `/lieu`. Chaque nombre d'habitants dit ce qu'il compte : le lieu, la province ou le
    // pays ; une province dont les lieux sont de plusieurs pays le dit, pour que ses habitants, tous pays confondus, ne contredisent pas
    // ceux du pays. Rien n'est additionné ici.
    public static class DossierTerritoire
    {
        public const string ATTENTE = "Lecture de la terre…", PAYS_EN_LECTURE = "Pays en lecture…";
        // Une terre que le joueur ne joue pas : un pays servi sans maison (une terre sans État nommée), ou un lieu sans pays.
        public const string SANS_ETAT = "Terre sans État";
        // Le seigneur d'un lieu dont la maison est plausible : le monde le sert comme une désignation, jamais comme une maison de l'histoire.
        public const string SEIGNEUR_LOCAL = "Seigneur local", SANS_SEIGNEUR = "Sans seigneur", NON_TRANSMIS = "non transmis";
        public const string SORTE_PLAUSIBLE = "plausible", SORTE_GRANDE_MAISON = "grande maison", SORTE_SEIGNEURIE = "seigneurie";
        public const string VASSAL = "Vassal de", ENSEMBLE = "Ensemble", PROVINCE = "Province", PARTAGEE = "Partagée avec", SEIGNEUR = "Seigneur";
        public const string DU_LIEU = "Habitants du lieu", DE_LA_PROVINCE = "Habitants de la province", DU_PAYS = "Habitants du pays";
        public const string LIEUX_SANS_MAITRE = "lieux sans maître";
        const string PAYS_SANS_NOM = "Pays sans nom", LIEU_SANS_NOM = "Lieu sans nom";
        // Au-delà, les pays d'une province partagée se comptent au lieu de se nommer : la ligne garde son libellé.
        const int LETTRES_DES_PAYS = 26;

        // Le lieu survolé, tel que `/lieu` le dit.
        sealed class LieuLu { public string Nom, Province, Seigneur; public long Habitants, DeLaProvince; }

        // L'infobulle d'un lieu : son pays en titre, son nom dessous, puis une ligne par chose à savoir. Ce qui n'est pas encore lu, ou manque, se dit
        // à la place du nom ; le pays se lit dès que les terres le sont.
        public static Bulle Dire(string erreur, DocumentDuMonde document, TerresDeLaCarte terres, long cellule, long rang)
        {
            string id = cellule.ToString(CultureInfo.InvariantCulture), attente = null; LieuLu lieu = null;
            try { if (erreur != null) attente = "Lecture indisponible : " + TexteDuMonde.Absence(erreur, id); else if (document == null) attente = ATTENTE; else lieu = Lire(document, cellule, rang); }
            catch (ArgumentException e) { attente = "Dossier incomplet : " + TexteDuMonde.Absence(e.Message, id); }

            string pays = terres?.PaysDuLieu(cellule, rang); bool jouable = pays != null && terres.MaisonDuPays(pays) != null;
            var b = new Bulle(terres == null ? PAYS_EN_LECTURE : pays == null ? SANS_ETAT : terres.NomDuPays(pays) ?? PAYS_SANS_NOM, attente ?? lieu.Nom);
            if (pays != null && !jouable) b.Ligne(SANS_ETAT, null, Ton.Sourd);
            else if (pays != null)
            {
                string suzerain = terres.SuzerainDe(pays), ensemble = terres.EnsembleDe(pays);
                if (suzerain != null) b.Ligne(VASSAL, terres.NomDuPays(suzerain) ?? PAYS_SANS_NOM.ToLowerInvariant()); else if (ensemble != null) b.Ligne(ENSEMBLE, ensemble);
            }
            if (lieu != null)
            {
                if (rang != 0) b.Ligne(PROVINCE, lieu.Province); var autres = Autres(terres, cellule, pays); if (autres != null) b.Ligne(PARTAGEE, autres);
                b.Ligne(DU_LIEU, TexteDuMonde.Nombre(lieu.Habitants)).Ligne(DE_LA_PROVINCE, TexteDuMonde.Nombre(lieu.DeLaProvince));
            }
            if (jouable) b.Ligne(DU_PAYS, terres.HabitantsDu(pays) is long n ? TexteDuMonde.Nombre(n) : MotsDuPays.ABSENTE);
            if (lieu != null) b.Ligne(SEIGNEUR, lieu.Seigneur);
            return b;
        }

        // Les autres pays de la province, nommés s'ils tiennent sur la ligne, comptés sinon ; nul quand elle est d'un seul pays.
        public static string Autres(TerresDeLaCarte terres, long cellule, string pays)
        {
            string sien = pays == null ? LIEUX_SANS_MAITRE : terres?.NomDuPays(pays) ?? PAYS_SANS_NOM; var autres = PaysDeLaProvince(terres, cellule); autres.Remove(sien);
            if (autres.Count == 0) return null; string noms = string.Join(", ", autres);
            return noms.Length <= LETTRES_DES_PAYS ? noms : TexteDuMonde.Nombre(autres.Count) + (autres.Count > 1 ? " pays" : " autre pays");
        }

        // Les pays des lieux de la terre, d'après `/terres` : celui du bourg, puis ceux de ses autres lieux dans l'ordre servi, chacun une fois ;
        // un lieu sans maître compte comme tel. Vide sans terres lues.
        public static List<string> PaysDeLaProvince(TerresDeLaCarte terres, long cellule)
        {
            var noms = new List<string>(); if (terres == null) return noms;
            var vus = new HashSet<string>();
            void Ajouter(string pays) { if (vus.Add(pays ?? "")) noms.Add(pays == null ? LIEUX_SANS_MAITRE : terres.NomDuPays(pays) ?? PAYS_SANS_NOM); }
            Ajouter(terres.PaysDuLieu(cellule, 0));
            foreach (var lieu in terres.AutresPaysDe(cellule)) Ajouter(lieu.Pays);
            return noms;
        }

        // Le lieu de ce rang ; refuse une terre différente, des lieux absents ou répétés, un bourg ou un lieu manquant. La province compte les
        // habitants de toute la terre, tous pays confondus.
        static LieuLu Lire(DocumentDuMonde document, long cellule, long rang)
        {
            var racine = document.Champs;
            if (DocumentDuMonde.Entier(racine, "cell_id") != cellule) throw new ArgumentException("Territoire différent de la sélection");
            var lieux = DocumentDuMonde.Tableau(racine, "lieux").Select(l => l as Dictionary<string, object> ?? throw new ArgumentException("Lieu illisible")).ToList();
            if (lieux.Count == 0) throw new ArgumentException("Aucun lieu transmis");
            var rangs = new HashSet<long>();
            foreach (var l in lieux) if (!rangs.Add(DocumentDuMonde.Entier(l, "rang"))) throw new ArgumentException("Rang de lieu répété");
            var bourg = lieux.FirstOrDefault(l => DocumentDuMonde.Entier(l, "rang") == 0) ?? throw new ArgumentException("Bourg absent de la terre");
            var lieu = lieux.FirstOrDefault(l => DocumentDuMonde.Entier(l, "rang") == rang) ?? throw new ArgumentException("Lieu absent de la terre");
            return new LieuLu { Nom = Nom(lieu), Province = Nom(bourg), Habitants = DocumentDuMonde.Entier(lieu, "population"), DeLaProvince = DocumentDuMonde.Entier(racine, "population"), Seigneur = Maitre(racine, lieu) };
        }

        // « de » devant un nom, élidé devant une voyelle (« d'Avignon », « d'Évreux ») ; un nom qui porte déjà sa particule
        // (« de Basse Haie », « d'Armagnac ») la garde seule ; un nom qui commence par « Le » ou « Les » les contracte (« du Souf »,
        // « du Mans », « des Andelys »), un nom en « La » ou « L' » garde son article (« de La Rochelle », « de L'île de Jura »).
        public static string De(string nom)
        {
            if (nom.StartsWith("de ", StringComparison.Ordinal) || nom.StartsWith("d'", StringComparison.Ordinal) || nom.StartsWith("d’", StringComparison.Ordinal)) return nom;
            if (nom.StartsWith("Le ", StringComparison.Ordinal)) return "du " + nom.Substring(3);
            if (nom.StartsWith("Les ", StringComparison.Ordinal)) return "des " + nom.Substring(4);
            if (nom.StartsWith("La ", StringComparison.Ordinal) || nom.StartsWith("L'", StringComparison.Ordinal) || nom.StartsWith("L’", StringComparison.Ordinal)) return "de " + nom;
            return nom.Length > 0 && "aeiouyàâäéèêëîïôöûùüÿœ".IndexOf(char.ToLowerInvariant(nom[0])) >= 0 ? "d'" + nom : "de " + nom;
        }

        // Le nom servi d'un lieu, une capitale devant : une campagne se sert en minuscules.
        static string Nom(Dictionary<string, object> lieu) => DocumentDuMonde.Valeur(lieu, "nom") is string nom && nom.Length > 0 ? char.ToUpperInvariant(nom[0]) + nom.Substring(1) : LIEU_SANS_NOM;

        // Le seigneur du lieu, selon la sorte que le dossier sert à sa maison : un seigneur plausible n'est pas une maison de l'histoire et
        // ne se nomme pas comme elle ; une grande maison ou une seigneurie se dit « maison » ; une autre sorte (une institution) se dit par
        // son nom seul. Une sorte ou un nom que le dossier ne sert pas se dit.
        static string Maitre(Dictionary<string, object> racine, Dictionary<string, object> lieu)
        {
            var maitre = DocumentDuMonde.Valeur(lieu, "maitre"); if (maitre == null) return SANS_SEIGNEUR;
            var maisons = DocumentDuMonde.Objet(DocumentDuMonde.Objet(racine, "noms"), "maisons");
            if (!(maitre is string id) || !maisons.TryGetValue(id, out var fiche) || !(fiche is Dictionary<string, object> maison)) return NON_TRANSMIS;
            string sorte = maison.TryGetValue("sorte", out var s) ? s as string : null; if (sorte == SORTE_PLAUSIBLE) return SEIGNEUR_LOCAL;
            if (sorte == null || !(maison.TryGetValue("nom", out var n) && n is string nom)) return NON_TRANSMIS;
            return sorte == SORTE_GRANDE_MAISON || sorte == SORTE_SEIGNEURIE ? "Maison " + De(nom) : nom;
        }
    }
}
