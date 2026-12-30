namespace Forge.Pont
{
    // De la carte au champ de bataille, et retour. La carte remet le numéro de la bataille à la scène qu'elle charge, le champ remet à la carte la cellule où il
    // s'est tenu : une prise efface la remise.
    public static class PassageALaBataille
    {
        public const string SCENE = "Forge_Montagne_Bataille";
        static (long bataille, int port)? remise; static (long bataille, long cellule)? retour;

        // Ouvre le champ de cette bataille par le fondu. Faux quand une autre vue s'ouvre déjà.
        public static bool Entrer(long bataille, int port)
        {
            if (TransitionDeVue.Lancer(SCENE, VueDuJeu.Ville, port) == null) return false; remise = (bataille, port); retour = null; return true;
        }
        public static (long bataille, int port)? Prendre() { var r = remise; remise = null; return r; }

        // Revient à la carte, à l'endroit de la bataille.
        public static bool Revenir(long bataille, long cellule, int port)
        {
            if (TransitionDeVue.Lancer(OuvertureDeLaCarte.SCENE, VueDuJeu.Carte, port) == null) return false; retour = (bataille, cellule); return true;
        }
        // D'où l'on revient : la bataille qu'on a menée et sa cellule. Nul quand la carte s'ouvre d'elle-même.
        public static (long bataille, long cellule)? PrendreLeRetour() { var r = retour; retour = null; return r; }
    }
}
