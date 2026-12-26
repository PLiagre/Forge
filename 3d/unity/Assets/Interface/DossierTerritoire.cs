using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using Forge.Pont;

namespace Forge.Interface
{
    // Les mots d'une terre, que l'infobulle de la carte et le panneau de la province écrivent pareil : le pays du lieu, d'après `/terres`,
    // puis ce lieu, sa province et son seigneur, d'après `/lieu`. Chaque nombre d'habitants dit ce qu'il compte : le pays, le lieu ou la
    // province ; une province dont les lieux sont de plusieurs pays les nomme, pour que ses habitants, tous pays confondus, ne
    // contredisent pas ceux du pays. Rien n'est additionné ici.
    public static class DossierTerritoire
    {
        public const string ATTENTE = "Lecture de la terre, de ses lieux et de ses réserves…";
        public const string PAYS_EN_LECTURE = "Pays en lecture…";
        // Une terre que le joueur ne joue pas : un pays servi sans maison (une terre sans État nommée), ou un lieu sans pays.
        public const string SANS_ETAT = "Terre sans État", ON_NE_LA_JOUE_PAS = "on ne la joue pas", AUCUN_PAYS = "aucun pays ne la tient";
        // Le seigneur d'un lieu dont la maison est plausible : le monde le sert comme une désignation, jamais comme une maison de l'histoire.
        public const string SEIGNEUR_LOCAL = "Seigneur local, que l'histoire ne nomme pas";
        public const string SORTE_PLAUSIBLE = "plausible", SORTE_GRANDE_MAISON = "grande maison", SORTE_SEIGNEURIE = "seigneurie";
        const string PAYS_SANS_NOM = "Pays sans nom", LIEUX_SANS_MAITRE = "lieux sans maître";
        const string SEP = " · ";

        // La ligne du pays du lieu, d'après `/terres`, d'un seul tenant : son nom, puis son suzerain (« vassal de France ») ou, sans
        // suzerain, l'ensemble qu'il porte, puis ses habitants servis, ou leur absence. Un pays servi sans maison est une terre sans
        // État nommée, un lieu sans pays une terre qu'aucun pays ne tient : l'une et l'autre disent qu'on ne les joue pas, sans habitants.
        // Avant la lecture des terres, l'attente.
        public static List<string> LignesDuPays(TerresDeLaCarte terres, long cellule, long rang)
        {
            if (terres == null) return new List<string> { PAYS_EN_LECTURE };
            string pays = terres.PaysDuLieu(cellule, rang);
            if (pays == null) return new List<string> { SANS_ETAT + SEP + AUCUN_PAYS + SEP + ON_NE_LA_JOUE_PAS };
            string nom = terres.NomDuPays(pays) ?? PAYS_SANS_NOM;
            if (terres.MaisonDuPays(pays) == null) return new List<string> { SANS_ETAT + SEP + nom + SEP + ON_NE_LA_JOUE_PAS };
            var ligne = new StringBuilder(nom);
            string suzerain = terres.SuzerainDe(pays), ensemble = terres.EnsembleDe(pays);
            if (suzerain != null) ligne.Append(SEP).Append(NomsCourbes.Vassalite(terres.NomDuPays(suzerain)) ?? "vassal d'un pays sans nom");
            else if (ensemble != null) ligne.Append(SEP).Append(ensemble);
            ligne.Append(SEP).Append(terres.HabitantsDu(pays) is long n ? Habitants(n) : "habitants non servis");
            return new List<string> { ligne.ToString() };
        }

        // Les lignes du lieu, d'après `/lieu` : le lieu et ses habitants, sa province et les siens, puis le seigneur du lieu ; ou l'attente, ou la cause.
        // `terres` nomme les pays d'une province partagée ; nulles, la province ne nomme aucun pays.
        public static List<string> LignesDuLieu(string erreur, DocumentDuMonde document, TerresDeLaCarte terres, long cellule, long rang)
        {
            string id = cellule.ToString(CultureInfo.InvariantCulture);
            try { return erreur != null ? new List<string> { "Lecture indisponible : " + TexteDuMonde.Absence(erreur, id) } : document == null ? new List<string> { ATTENTE } : EnTete(document, terres, cellule, rang); }
            catch (ArgumentException e) { return new List<string> { "Dossier incomplet : " + TexteDuMonde.Absence(e.Message, id) }; }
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

        // « A et B », « A, B et C ».
        static string Enumerer(IReadOnlyList<string> noms) => noms.Count == 1 ? noms[0] : string.Join(", ", noms.Take(noms.Count - 1)) + " et " + noms[noms.Count - 1];

        static string Habitants(long n) => TexteDuMonde.Nombre(n) + (n > 1 ? " habitants" : " habitant");

        // Les trois lignes du lieu de ce rang ; refuse une terre différente, des lieux absents ou répétés, un bourg ou un lieu manquant.
        // La province compte les habitants de toute la terre, tous pays confondus : quand ses lieux sont de plusieurs pays, elle les nomme.
        static List<string> EnTete(DocumentDuMonde document, TerresDeLaCarte terres, long cellule, long rang)
        {
            var racine = document.Champs;
            if (DocumentDuMonde.Entier(racine, "cell_id") != cellule) throw new ArgumentException("Territoire différent de la sélection");
            var lieux = DocumentDuMonde.Tableau(racine, "lieux").Select(l => l as Dictionary<string, object> ?? throw new ArgumentException("Lieu illisible")).ToList();
            if (lieux.Count == 0) throw new ArgumentException("Aucun lieu transmis");
            var rangs = new HashSet<long>();
            foreach (var l in lieux) if (!rangs.Add(DocumentDuMonde.Entier(l, "rang"))) throw new ArgumentException("Rang de lieu répété");
            var bourg = lieux.FirstOrDefault(l => DocumentDuMonde.Entier(l, "rang") == 0) ?? throw new ArgumentException("Bourg absent de la terre");
            var lieu = lieux.FirstOrDefault(l => DocumentDuMonde.Entier(l, "rang") == rang) ?? throw new ArgumentException("Lieu absent de la terre");
            var pays = PaysDeLaProvince(terres, cellule);
            return new List<string>
            {
                Nom(lieu) + " : " + Habitants(DocumentDuMonde.Entier(lieu, "population")) + " dans ce lieu",
                "Province " + De(Nom(bourg)) + (pays.Count > 1 ? SEP + "partagée : " + Enumerer(pays) : "") + SEP + Habitants(DocumentDuMonde.Entier(racine, "population")),
                Seigneur(racine, lieu),
            };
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

        static string Nom(Dictionary<string, object> lieu) => DocumentDuMonde.Valeur(lieu, "nom") as string ?? "Nom du lieu non transmis";

        // Le seigneur du lieu, selon la sorte que le dossier sert à sa maison : un seigneur plausible n'est pas une maison de l'histoire et
        // ne se nomme pas comme elle ; une grande maison ou une seigneurie se dit « maison » ; une autre sorte (une institution) se dit par
        // son nom seul. « Sans seigneur » pour un lieu sans maître ; une sorte ou un nom que le dossier ne sert pas se dit.
        static string Seigneur(Dictionary<string, object> racine, Dictionary<string, object> lieu)
        {
            var maitre = DocumentDuMonde.Valeur(lieu, "maitre");
            if (maitre == null) return "Sans seigneur";
            var maisons = DocumentDuMonde.Objet(DocumentDuMonde.Objet(racine, "noms"), "maisons");
            if (!(maitre is string id) || !maisons.TryGetValue(id, out var fiche)
                || !(fiche is Dictionary<string, object> maison)) return "Seigneur : nom non transmis";
            string sorte = maison.TryGetValue("sorte", out var s) ? s as string : null;
            if (sorte == SORTE_PLAUSIBLE) return SEIGNEUR_LOCAL;
            string nom = maison.TryGetValue("nom", out var n) && n is string texte ? texte : "nom non transmis";
            if (sorte == null) return "Seigneur : " + nom + ", sorte non transmise";
            return "Seigneur : " + (sorte == SORTE_GRANDE_MAISON || sorte == SORTE_SEIGNEURIE ? "maison " : "") + nom;
        }
    }
}
