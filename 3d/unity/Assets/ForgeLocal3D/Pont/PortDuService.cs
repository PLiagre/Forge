using System;
using System.Globalization;

namespace Forge.Pont
{
    // Le port du service que toutes les vues interrogent : celui que la ligne de commande nomme (`-forgePort`), sinon celui de jeu/sim/service.py. Deux jeux, ou un
    // jeu et une capture, tournent ensemble quand chacun a le sien. Aucune vue ne garde le sien dans sa scène : elle lirait le monde d'un autre.
    public static class PortDuService
    {
        public const string ARGUMENT = "-forgePort"; const int DERNIER = 65535;
        public static readonly int Valeur = Lire(Environment.GetCommandLineArgs());

        // Mal écrit, il se refuse : le port par défaut montrerait un autre monde que celui demandé.
        public static int Lire(string[] arguments)
        {
            int i = Array.IndexOf(arguments, ARGUMENT); if (i < 0) return PanneauLieu.DEFAULT_SERVICE_PORT; string lu = i + 1 < arguments.Length ? arguments[i + 1] : "rien";
            return int.TryParse(lu, NumberStyles.None, CultureInfo.InvariantCulture, out int port) && port > 0 && port <= DERNIER ? port : throw new ArgumentException(ARGUMENT + " : un port attendu, reçu « " + lu + " »");
        }
    }
}
