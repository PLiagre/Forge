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
    // joueur. Le service doit porter son drapeau d'épreuve et son horloge être arrêtée ; sinon il refuse, et l'écran dit pourquoi. `-forgePort` nomme le service.
    public sealed class EssaiDeBataille
    {
        public const string ARGUMENT = "-forgeBataille", ARGUMENT_DU_PORT = "-forgePort", MAISON = "grande-12"; static readonly TimeSpan DELAI = TimeSpan.FromSeconds(60);
        public int Hommes, Adversaires, Port = PanneauLieu.DEFAULT_SERVICE_PORT; public string Role;

        // Nul quand la ligne de commande n'en demande pas ; mal écrite, elle se refuse.
        public static EssaiDeBataille Lire(string[] arguments)
        {
            int i = Array.IndexOf(arguments, ARGUMENT); if (i < 0) return null; if (i + 1 >= arguments.Length) throw new ArgumentException(ARGUMENT + " : deux nombres d'hommes attendus, « 1500,1400 »");
            var mots = arguments[i + 1].Split(','); int N(string s) => int.TryParse(s, NumberStyles.None, CultureInfo.InvariantCulture, out int n) && n > 0 ? n : throw new ArgumentException(ARGUMENT + " : un nombre d'hommes attendu, reçu « " + s + " »"); if (mots.Length < 2) throw new ArgumentException(ARGUMENT + " : deux nombres d'hommes attendus, reçu « " + arguments[i + 1] + " »");
            var e = new EssaiDeBataille { Hommes = N(mots[0]), Adversaires = N(mots[1]), Role = mots.Length > 2 ? mots[2] : null }; if (e.Role != null && e.Role != CampDeBataille.ASSAILLANT && e.Role != CampDeBataille.DEFENSEUR) throw new ArgumentException(ARGUMENT + " : « assaillant » ou « defenseur » attendu, reçu « " + e.Role + " »");
            int p = Array.IndexOf(arguments, ARGUMENT_DU_PORT); if (p >= 0 && p + 1 < arguments.Length) e.Port = int.Parse(arguments[p + 1], CultureInfo.InvariantCulture); return e;
        }
        // L'essai qu'une capture veut ouvrir, posé avant de charger la scène ; il passe devant la ligne de commande.
        public static EssaiDeBataille Voulu;
        public static EssaiDeBataille AuLancement => Voulu ?? Lire(Environment.GetCommandLineArgs());

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Ouvrir() { if (Array.IndexOf(Environment.GetCommandLineArgs(), ARGUMENT) >= 0 && SceneManager.GetActiveScene().name != ChampDeBataille.SCENE) SceneManager.LoadScene(ChampDeBataille.SCENE); }

        // Hors du fil principal. Une bataille qui attend déjà le joueur est celle qu'on ouvre.
        public DossierDeBataille Monter()
        {
            using (var horloge = new ClientHorloge(Port, DELAI)) using (var intention = new ClientIntention(Port, DELAI)) using (var client = new ClientBataille(Port, DELAI)) using (var monde = new ClientMonde(Port, DELAI))
            {
                string Deposer(string json) { var r = intention.Deposer(json); return r.Acceptee ? null : r.Presente ? r.Erreur : r.Absence; }
                var h = horloge.Lire(); if (!h.Presente) return DossierDeBataille.Manque(h.Absence); if (h.Donnees.Bataille is long deja) return DossierDeBataille.Lire(Port, deja); var lu = monde.LireAvecMaison(); if (!lu.Presente) return DossierDeBataille.Manque(lu.Absence); string maison = lu.Donnees.MaisonDuJoueur, refus;
                if (maison == null) { maison = MAISON; refus = Deposer("{\"type\":\"choisir_depart\",\"maison\":\"" + MAISON + "\"}"); if (refus != null) return DossierDeBataille.Manque(refus); var un = horloge.Jouer(1); if (!un.Presente) return DossierDeBataille.Manque(un.Absence); }
                refus = Deposer(IntentionsDeBataille.Commander(maison, true)); if (refus != null) return DossierDeBataille.Manque(refus); var monte = client.MonterUneBataille(Hommes, Adversaires, Role); if (!monte.Presente) return DossierDeBataille.Manque(monte.Absence); var jour = horloge.Jouer(1); if (!jour.Presente) return DossierDeBataille.Manque(jour.Absence);
                h = horloge.Lire(); return !h.Presente ? DossierDeBataille.Manque(h.Absence) : h.Donnees.Bataille is long id ? DossierDeBataille.Lire(Port, id) : DossierDeBataille.Manque("bataille : le monde n'en a pas ouvert");
            }
        }
    }
}
