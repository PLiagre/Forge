using System;
using System.Globalization;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace Forge.Bataille
{
    // Lancé avec `-forgeBataille <hommes>,<adversaires>[,assaillant|defenseur]`, le jeu s'ouvre sur un champ de bataille : il demande au monde de mettre deux armées face à face et livre celle du
    // joueur. Avec `-forgeSiege <assaillants>,<jours>[,defenseur|assaillant[,<garnison>]]`, il s'ouvre dans une ville assiégée depuis tant de jours, le matin de l'assaut : la capitale du joueur, qu'il
    // défend, ou la place ennemie la plus proche, qu'il attaque. Le service doit porter son drapeau d'épreuve et son horloge être arrêtée ; sinon il refuse, et l'écran dit pourquoi. `-forgePort` nomme le service.
    public sealed class EssaiDeBataille
    {
        public const string ARGUMENT = "-forgeBataille", ARGUMENT_DU_SIEGE = "-forgeSiege", ARGUMENT_DU_PORT = "-forgePort", MAISON = "grande-12"; static readonly TimeSpan DELAI = TimeSpan.FromSeconds(60);
        public int Hommes, Adversaires, Jours, Garnison, Port = PanneauLieu.DEFAULT_SERVICE_PORT; public string Role; // `Jours`, au-dessus de zéro : un siège de tant de jours, mené par `Hommes` assaillants ; `Garnison` nulle : celle que le monde lui trouve
        public bool Siege => Jours > 0;

        // Nul quand la ligne de commande n'en demande pas ; mal écrite, elle se refuse.
        public static EssaiDeBataille Lire(string[] arguments)
        {
            int i = Array.FindIndex(arguments, a => a == ARGUMENT || a == ARGUMENT_DU_SIEGE); if (i < 0) return null; string lequel = arguments[i]; bool siege = lequel == ARGUMENT_DU_SIEGE; string attendu = siege ? "des hommes et des jours attendus, « 2500,20 »" : "deux nombres d'hommes attendus, « 1500,1400 »"; if (i + 1 >= arguments.Length) throw new ArgumentException(lequel + " : " + attendu);
            var mots = arguments[i + 1].Split(','); int N(string s) => int.TryParse(s, NumberStyles.None, CultureInfo.InvariantCulture, out int n) && n > 0 ? n : throw new ArgumentException(lequel + " : un nombre attendu, reçu « " + s + " »"); if (mots.Length < 2) throw new ArgumentException(lequel + " : " + attendu + ", reçu « " + arguments[i + 1] + " »");
            var e = new EssaiDeBataille { Hommes = N(mots[0]), Role = mots.Length > 2 ? mots[2] : null }; if (siege) { e.Jours = N(mots[1]); if (mots.Length > 3) e.Garnison = N(mots[3]); } else e.Adversaires = N(mots[1]); if (e.Role != null && e.Role != CampDeBataille.ASSAILLANT && e.Role != CampDeBataille.DEFENSEUR) throw new ArgumentException(lequel + " : « assaillant » ou « defenseur » attendu, reçu « " + e.Role + " »");
            int p = Array.IndexOf(arguments, ARGUMENT_DU_PORT); if (p >= 0 && p + 1 < arguments.Length) e.Port = int.Parse(arguments[p + 1], CultureInfo.InvariantCulture); return e;
        }
        // L'essai qu'une capture veut ouvrir, posé avant de charger la scène ; il passe devant la ligne de commande.
        public static EssaiDeBataille Voulu;
        public static EssaiDeBataille AuLancement => Voulu ?? Lire(Environment.GetCommandLineArgs());

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Ouvrir() { if (Array.Exists(Environment.GetCommandLineArgs(), a => a == ARGUMENT || a == ARGUMENT_DU_SIEGE) && SceneManager.GetActiveScene().name != ChampDeBataille.SCENE) SceneManager.LoadScene(ChampDeBataille.SCENE); }

        // Hors du fil principal. Une bataille qui attend déjà le joueur est celle qu'on ouvre.
        public DossierDeBataille Monter()
        {
            using (var horloge = new ClientHorloge(Port, DELAI)) using (var intention = new ClientIntention(Port, DELAI)) using (var client = new ClientBataille(Port, DELAI)) using (var monde = new ClientMonde(Port, DELAI))
            {
                string Deposer(string json) { var r = intention.Deposer(json); return r.Acceptee ? null : r.Presente ? r.Erreur : r.Absence; }
                var h = horloge.Lire(); if (!h.Presente) return DossierDeBataille.Manque(h.Absence); if (h.Donnees.Bataille is long deja) return DossierDeBataille.Lire(Port, deja); var lu = monde.LireAvecMaison(); if (!lu.Presente) return DossierDeBataille.Manque(lu.Absence); string maison = lu.Donnees.MaisonDuJoueur, refus;
                if (maison == null) { maison = MAISON; refus = Deposer("{\"type\":\"choisir_depart\",\"maison\":\"" + MAISON + "\"}"); if (refus != null) return DossierDeBataille.Manque(refus); var un = horloge.Jouer(1); if (!un.Presente) return DossierDeBataille.Manque(un.Absence); }
                refus = Deposer(IntentionsDeBataille.Commander(maison, true)); if (refus != null) return DossierDeBataille.Manque(refus); var monte = Siege ? client.MonterUnSiege(Hommes, Jours, Role, null, Garnison > 0 ? Garnison : (int?)null) : client.MonterUneBataille(Hommes, Adversaires, Role); if (!monte.Presente) return DossierDeBataille.Manque(monte.Absence);
                if (Siege && Role == CampDeBataille.ASSAILLANT) { refus = Deposer(IntentionsDeGuerre.DonnerLAssaut(maison, monte.Donnees.Armee)); if (refus != null) return DossierDeBataille.Manque(refus); } var jour = horloge.Jouer(1); if (!jour.Presente) return DossierDeBataille.Manque(jour.Absence);
                h = horloge.Lire(); return !h.Presente ? DossierDeBataille.Manque(h.Absence) : h.Donnees.Bataille is long id ? DossierDeBataille.Lire(Port, id) : DossierDeBataille.Manque("bataille : le monde n'en a pas ouvert");
            }
        }
    }
}
