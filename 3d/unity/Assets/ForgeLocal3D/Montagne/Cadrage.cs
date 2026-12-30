using UnityEngine;

namespace Forge.Montagne
{
    // Ce que le site ne dit pas de la vue qu'on a de la ville : l'altitude d'où partent la brume et la neige, ce que la lumière du ciel voit de près, jusqu'où vont la ville et ses rives,
    // et le relief de l'horizon. Tant qu'on n'en dit rien, c'est la vue de Chambéry. Les distances se comptent depuis l'origine du site.
    public sealed class Cadrage
    {
        public float Altitude = 275;
        public Vector2 CoinDuCiel = new Vector2(-330, -330); public float CoteDuCiel = 980;  // le bourg, le château, le village
        public Vector2 Milieu = new Vector2(40, 10); public float Rayon = 235;               // la ville : nul arbre seul n'y pousse
        public Vector2 MilieuDesRives = new Vector2(0, 100); public float Rives = 520;       // l'eau que bordent des saules
        public float SansHaie;                                                               // un champ plus proche que cela n'a pas de haie
        public Texture2D Horizon;                                                            // les hauteurs au-delà du site, telles que `Lointain` les lit ; nulles, ce sont celles des réglages
        public bool CroixDeSavoie = true;                                                    // elle pend aux portes des murs
    }
}
