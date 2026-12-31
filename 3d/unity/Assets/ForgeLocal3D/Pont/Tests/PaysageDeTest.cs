using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace Forge.Pont.Tests {
    // Un paysage dicté : un lieu par terre, de rang 0, relu comme la réponse de `/paysage`. Publique : les tests de l'interface en posent un aussi.
    public static class PaysageDeTest {
        // Un lieu : sa terre, sa place servie, son nom (nul : le monde ne le nomme pas), ce qu'il est, son château, ses maisons et ce qui s'y passe.
        public readonly struct Lieu {
            public readonly long CellId; public readonly double X, Y; public readonly string Nom, Sorte; public readonly bool Chateau; public readonly int Maisons; public readonly string[] Etats, Batis;
            public Lieu(long cellId, double x, double y, string nom = null, string sorte = PaysageLu.VILLAGE, bool chateau = false, int maisons = 12, params string[] etats) : this(cellId, x, y, nom, sorte, chateau, maisons, etats, null) { }
            private Lieu(long cellId, double x, double y, string nom, string sorte, bool chateau, int maisons, string[] etats, string[] batis) { Batis = batis; CellId = cellId; X = x; Y = y; Nom = nom; Sorte = sorte; Chateau = chateau; Maisons = maisons; Etats = etats; }
            // Le même, dont la province a achevé ces bâtiments.
            public Lieu Avec(params string[] batis) => new Lieu(CellId, X, Y, Nom, Sorte, Chateau, Maisons, Etats, batis);
        }
        public static PaysageLu De(params Lieu[] lieux) => De(PaysageLu.CATHOLIQUE, 800, 11, lieux);
        // Le même, sous un culte et un climat dictés, les mêmes partout.
        public static PaysageLu De(string culte, int pluieMm, double moyenneC, params Lieu[] lieux) {
            string N(double x) => x.ToString(CultureInfo.InvariantCulture); string Mots(IEnumerable<string> mots) => string.Join(",", mots.Select(m => "\"" + m + "\""));
            string Terre(Lieu l) => "{\"cell_id\":" + l.CellId + ",\"pluie_mm_par_an\":" + pluieMm + ",\"temperature_moyenne_c\":" + N(moyenneC) + ",\"temperatures_c\":[2,20],\"culte\":\"" + culte + "\",\"batis\":[" + Mots(l.Batis ?? new string[0]) + "],\"lieux\":[{\"rang\":0,\"x_m\":" + N(l.X) + ",\"y_m\":" + N(l.Y) + ",\"nom\":" + (l.Nom == null ? "null" : "\"" + l.Nom + "\"")
                + ",\"sorte\":\"" + l.Sorte + "\",\"chateau\":" + (l.Chateau ? "true" : "false") + ",\"maisons\":" + l.Maisons + ",\"couvert\":[400,200,300,50,0,50],\"etats\":[" + Mots(l.Etats ?? new string[0]) + "]}]}";
            var lu = ClientPaysage.Relire("{\"tick\":5,\"date\":{\"annee\":1400,\"jour_de_l_annee\":6},\"couverts\":[" + Mots(PaysageLu.COUVERTS) + "],\"jours_des_temperatures\":[15,196],\"cell_count\":" + lieux.Length + ",\"cells\":[" + string.Join(",", lieux.Select(Terre)) + "]}");
            return lu.Presente ? lu.Donnees : throw new InvalidOperationException("le paysage dicté ne se relit pas : " + lu.Absence);
        }
    }
}
