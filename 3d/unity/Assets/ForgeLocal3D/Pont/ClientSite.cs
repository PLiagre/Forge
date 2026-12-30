using System;
using System.Collections.Generic;
using System.Globalization;
using System.Net.Http;
using UnityEngine;

namespace Forge.Pont
{
    // Le site d'une ville dessinée, tel que `sim/site1400.py` le sert : relief, eau, rues, lots, murs, forteresse. Repère du
    // plan : x vers l'est, y vers le nord, en mètres. Un point d'une rue ou de la rivière porte en z son altitude.
    public sealed class SiteLu
    {
        public long CellId; public string Nom;
        public Vector2 Coin; public float Pas; public int Cote; public float[] Hauteurs; // rangées du sud au nord, en mètres
        public float PasDuTerrain; public string[] Terrain;                             // 0 pente trop raide, 1 sol à bâtir, 2 eau
        public float PasDuCouvert; public string[] Couvert; public int BoisDes;         // le bois, de 0 à 9 ; à partir de quand il s'abat
        public CarriereDuSite Carriere;
        public string NomDeLEau; public float LargeurDeLEau; public Vector3[] Eau;
        public Vector2[] Place;
        public List<RueDuSite> Rues = new List<RueDuSite>();
        public List<PontDuSite> Ponts = new List<PontDuSite>();
        public List<EnceinteDuSite> Enceintes = new List<EnceinteDuSite>();
        public string NomDeLaForteresse; public float NiveauDeLaForteresse; public string[] EtapesDeLaForteresse; public Vector2[] Cour; // celle du château
        public List<OuvrageDuSite> Ouvrages = new List<OuvrageDuSite>();
        public List<TerrasseDuSite> Terrasses = new List<TerrasseDuSite>();
        public List<OuvrageDuSite> Communs = new List<OuvrageDuSite>();
        public List<ChampDuSite> Champs = new List<ChampDuSite>();
        public List<ZoneDuSite> Zones = new List<ZoneDuSite>();                          // les quartiers, et qui y vit
        public List<LotDuSite> Lots = new List<LotDuSite>();
        public HashSet<string> Parties = new HashSet<string>();                          // ce que la ville a au premier jour : village, enceinte, forteresse
        public int EtapeDeLaForteresse, EtapeDeLEnceinte;                                // 0 : il n'y en a pas
        public double ABatirM2, LibreM2, LibreDansLesMursM2;                              // le sol à bâtir au premier jour, compté par le monde
    }

    public sealed class RueDuSite { public string Nom, Sorte, Quartier; public float LargeurM; public Vector3[] Axe; }
    public sealed class PontDuSite { public string Nom; public Vector3 Milieu; public float Cap; public int Arches; }
    // Un mur qui fait tout le tour redit son premier point au bout ; un autre s'arrête là où le rocher le remplace.
    public sealed class EnceinteDuSite
    {
        public string Nom; public Vector2[] Contour; public List<(string nom, Vector2 ou)> Portes = new List<(string, Vector2)>();
        public bool Fermee => Contour.Length > 3 && Vector2.Distance(Contour[0], Contour[Contour.Length - 1]) < 0.01f;
        public int Angles => Fermee ? Contour.Length - 1 : Contour.Length;
        // Les points voisins d'un angle ; lui-même au bout d'un mur qui s'arrête.
        public Vector2 Avant(int angle) => Contour[angle > 0 ? angle - 1 : Fermee ? Contour.Length - 2 : 0];
        public Vector2 Apres(int angle) => Contour[angle + 1 < Contour.Length ? angle + 1 : Fermee ? 1 : angle];
    }
    public sealed class TerrasseDuSite { public string Nom; public float Niveau; public Vector2[] Contour; }
    public sealed class ChampDuSite { public string Culture; public Vector2[] Contour; }
    public sealed class ZoneDuSite { public string Nom, Classe; public Vector2[] Contour; }
    // D'où vient la pierre : une entaille dans un coteau. Son lacet tourne le dos au front de taille.
    public sealed class CarriereDuSite { public string Nom; public Vector2 Milieu; public float Cap, Largeur, Profondeur, Niveau; }

    // Un ouvrage de la forteresse ou un bâtiment commun : sa sorte et ses mesures. Une courtine a ses points, dehors à droite ;
    // tout le reste a le milieu de son emprise et son lacet. `JusquA` : la dernière étape où il tient, 0 s'il reste toujours.
    public sealed class OuvrageDuSite
    {
        public string Sorte, Nom; public int Etape, JusquA; public Vector2 Milieu; public float Cap; public Vector2[] Points;
        public int Travees, Niveaux, Arches, Fermes; public bool Flanquee, Tourelle, Hourdee;
        public bool Tient(int etape) => Etape <= etape && (JusquA == 0 || etape <= JusquA);
    }

    // Un lot : sa façade, vue de la rue de gauche à droite, la maison qu'il porte ou porterait, et sa cour.
    public sealed class LotDuSite
    {
        public int Rang; public Vector2 A, B; public float Profondeur, Fond; public string Quartier, Usage, Classe; public int Foyers, Niveau, Etages, Zone; public bool Pignon; // `Zone` : son rang dans `SiteLu.Zones` ; `Classe` : la sienne
        public float Largeur => Vector2.Distance(A, B);
        public Vector2 Vers => (B - A).normalized;
        public Vector2 VersLeFond { get { var d = Vers; return new Vector2(-d.y, d.x); } }
        // Le même lot, sa maison devenue ce que le monde en dit aujourd'hui.
        public bool Boutique => Usage != "logis" && Usage != "etable"; // une échoppe ou un atelier : son rez-de-chaussée s'ouvre sur la rue
        public LotDuSite Avec(string usage, int niveau, int etages) { var l = (LotDuSite)MemberwiseClone(); l.Usage = usage; l.Niveau = niveau; l.Etages = etages; return l; }
    }

    // Lit GET /site?cell=X. Une clé absente ou mal formée refuse le site en la nommant : rien n'est deviné.
    public sealed class ClientSite : IDisposable
    {
        readonly ServiceLocal service;
        public ClientSite(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "site : "); }
        public void Dispose() => service.Dispose();
        public Lecture<SiteLu> Lire(long cellule) => service.Demander(HttpMethod.Get, "/site?cell=" + cellule.ToString(CultureInfo.InvariantCulture), Site);

        // Le même contrat, d'un texte déjà lu.
        public static Lecture<SiteLu> Relire(string json)
        {
            try { return Lecture<SiteLu>.De(Site(LecteurJson.LireObjet(json))); }
            catch (ErreurJson erreur) { return Lecture<SiteLu>.Absent("site : " + erreur.Message); }
            catch (ServiceLocal.Refusee refus) { return Lecture<SiteLu>.Absent("site : " + refus.Message); }
        }

        static SiteLu Site(Dictionary<string, object> r)
        {
            var s = new SiteLu { CellId = ServiceLocal.Entier(r, "cell_id", 0), Nom = Texte(r, "nom") };
            var relief = Objet(r, "relief"); s.Coin = Point(Liste(relief, "relief.coin"), "relief.coin"); s.Pas = Reel(relief, "relief.pas"); s.Cote = (int)ServiceLocal.Entier(relief, "relief.cote", 2);
            double bas = Reel(relief, "relief.bas_dm"); var lignes = Liste(relief, "relief.lignes");
            if (lignes.Count != s.Cote) throw new ServiceLocal.Refusee("clé relief.lignes : " + s.Cote + " rangées attendues, reçu " + lignes.Count);
            s.Hauteurs = new float[s.Cote * s.Cote];
            for (int j = 0; j < s.Cote; j++)
            {
                if (!(lignes[j] is List<object> l) || l.Count != s.Cote) throw new ServiceLocal.Refusee("clé relief.lignes[" + j + "] : " + s.Cote + " écarts attendus");
                double h = bas; for (int i = 0; i < s.Cote; i++) { h += (double)l[i]; s.Hauteurs[j * s.Cote + i] = (float)(h / 10); }
            }
            var terrain = Objet(r, "terrain"); s.PasDuTerrain = Reel(terrain, "terrain.pas"); s.Terrain = Rangees(terrain, "terrain.lignes");
            var couvert = Objet(r, "couvert"); s.PasDuCouvert = Reel(couvert, "couvert.pas"); s.Couvert = Rangees(couvert, "couvert.lignes"); s.BoisDes = (int)ServiceLocal.Entier(couvert, "couvert.bois_des", 1);
            var carriere = Objet(r, "carriere"); s.Carriere = new CarriereDuSite { Nom = Texte(carriere, "carriere.nom"), Milieu = new Vector2(Reel(carriere, "carriere.x"), Reel(carriere, "carriere.y")), Cap = Reel(carriere, "carriere.cap"), Largeur = Reel(carriere, "carriere.largeur_m"), Profondeur = Reel(carriere, "carriere.profondeur_m"), Niveau = Reel(carriere, "carriere.z") };
            var eau = Objet(r, "eau"); s.NomDeLEau = Texte(eau, "eau.nom"); s.LargeurDeLEau = Reel(eau, "eau.largeur_m"); s.Eau = Points3(eau, "eau.axe"); s.Place = Points(r, "place");
            foreach (var (o, c) in Objets(r, "rues")) s.Rues.Add(new RueDuSite { Nom = Texte(o, c + ".nom"), Sorte = Texte(o, c + ".sorte"), Quartier = Texte(o, c + ".quartier"), LargeurM = Reel(o, c + ".largeur_m"), Axe = Points3(o, c + ".axe") });
            foreach (var (o, c) in Objets(r, "ponts")) s.Ponts.Add(new PontDuSite { Nom = Texte(o, c + ".nom"), Milieu = new Vector3(Reel(o, c + ".x"), Reel(o, c + ".y"), Reel(o, c + ".z")), Cap = Reel(o, c + ".cap"), Arches = (int)ServiceLocal.Entier(o, c + ".arches", 1) });
            foreach (var (o, c) in Objets(r, "enceintes"))
            {
                var e = new EnceinteDuSite { Nom = Texte(o, c + ".nom"), Contour = Points(o, c + ".contour") };
                foreach (var (p, q) in Objets(o, c + ".portes")) e.Portes.Add((Texte(p, q + ".nom"), new Vector2(Reel(p, q + ".x"), Reel(p, q + ".y"))));
                s.Enceintes.Add(e);
            }
            var forteresse = Objet(r, "forteresse"); s.NomDeLaForteresse = Texte(forteresse, "forteresse.nom"); s.NiveauDeLaForteresse = Reel(forteresse, "forteresse.niveau"); s.EtapesDeLaForteresse = Rangees(forteresse, "forteresse.etapes"); s.Cour = Points(forteresse, "forteresse.cour");
            foreach (var (o, c) in Objets(forteresse, "forteresse.ouvrages")) s.Ouvrages.Add(Ouvrage(o, c));
            foreach (var (o, c) in Objets(r, "terrasses")) s.Terrasses.Add(new TerrasseDuSite { Nom = Texte(o, c + ".nom"), Niveau = Reel(o, c + ".niveau"), Contour = Points(o, c + ".contour") });
            foreach (var (o, c) in Objets(r, "communs")) s.Communs.Add(Ouvrage(o, c));
            foreach (var (o, c) in Objets(r, "champs")) s.Champs.Add(new ChampDuSite { Culture = Texte(o, c + ".culture"), Contour = Points(o, c + ".contour") });
            foreach (var (o, c) in Objets(r, "zones")) s.Zones.Add(new ZoneDuSite { Nom = Texte(o, c + ".nom"), Classe = Texte(o, c + ".classe"), Contour = Points(o, c + ".contour") });
            Lots(s, Objet(r, "lots"));
            var jour = Objet(r, "premier_jour"); foreach (string p in Rangees(jour, "premier_jour.parties", true)) s.Parties.Add(p);
            s.EtapeDeLaForteresse = (int)ServiceLocal.Entier(jour, "premier_jour.forteresse", 0); s.EtapeDeLEnceinte = (int)ServiceLocal.Entier(jour, "premier_jour.enceinte", 0);
            s.ABatirM2 = ServiceLocal.Entier(jour, "premier_jour.a_batir_m2", 0); s.LibreM2 = ServiceLocal.Entier(jour, "premier_jour.libre_m2", 0); s.LibreDansLesMursM2 = ServiceLocal.Entier(jour, "premier_jour.libre_dans_les_murs_m2", 0);
            return s;
        }

        static OuvrageDuSite Ouvrage(Dictionary<string, object> o, string c)
        {
            int N(string cle) => o.ContainsKey(cle) ? (int)ServiceLocal.Entier(o, c + "." + cle, 0) : 0;
            bool B(string cle) => o.TryGetValue(cle, out object v) && v is bool b && b;
            var u = new OuvrageDuSite { Sorte = Texte(o, c + ".sorte"), Nom = o.ContainsKey("nom") ? Texte(o, c + ".nom") : null, Etape = N("etape"), JusquA = N("jusqu_a"), Travees = N("travees"), Niveaux = N("niveaux"), Arches = N("arches"), Fermes = N("fermes"),
                Flanquee = B("flanquee"), Tourelle = B("tourelle"), Hourdee = B("hourdee") };
            if (o.ContainsKey("points")) u.Points = Points(o, c + ".points");
            else { u.Milieu = new Vector2(Reel(o, c + ".x"), Reel(o, c + ".y")); u.Cap = Reel(o, c + ".cap"); }
            return u;
        }

        // Les lots viennent en lignes ; `champs` nomme leurs colonnes, dans l'ordre où elles arrivent.
        static void Lots(SiteLu s, Dictionary<string, object> lots)
        {
            string[] champs = Rangees(lots, "lots.champs"); var lignes = Liste(lots, "lots.lignes");
            int Rang(string champ) { int k = Array.IndexOf(champs, champ); return k >= 0 ? k : throw new ServiceLocal.Refusee("clé lots.champs : la colonne " + champ + " manque"); }
            int ax = Rang("ax"), ay = Rang("ay"), bx = Rang("bx"), by = Rang("by"), profondeur = Rang("profondeur_m"), fond = Rang("fond_m"), quartier = Rang("quartier"), foyers = Rang("foyers"), niveau = Rang("niveau"), etages = Rang("etages"), usage = Rang("usage"), pignon = Rang("pignon"), zone = Rang("zone");
            for (int i = 0; i < lignes.Count; i++)
            {
                string c = "lots.lignes[" + i + "]"; if (!(lignes[i] is List<object> l) || l.Count != champs.Length) throw new ServiceLocal.Refusee("clé " + c + " : " + champs.Length + " valeurs attendues");
                float R(int k) => (float)ServiceLocal.Nombre(l[k], c); string T(int k) => l[k] as string ?? throw ServiceLocal.Refus(c, "un texte", l[k]);
                s.Lots.Add(new LotDuSite { Rang = i, A = new Vector2(R(ax), R(ay)), B = new Vector2(R(bx), R(by)), Profondeur = R(profondeur), Fond = R(fond), Quartier = T(quartier), Usage = T(usage), Foyers = (int)R(foyers), Niveau = (int)R(niveau), Etages = (int)R(etages), Zone = (int)R(zone), Pignon = R(pignon) > 0 });
                var lot = s.Lots[i]; if (lot.Zone < 0 || lot.Zone >= s.Zones.Count) throw new ServiceLocal.Refusee("clé " + c + " : la zone " + lot.Zone + " n'est pas de ce site"); lot.Classe = s.Zones[lot.Zone].Classe;
            }
        }

        static Dictionary<string, object> Objet(Dictionary<string, object> o, string chemin) { object v = ServiceLocal.Valeur(o, chemin); return v as Dictionary<string, object> ?? throw ServiceLocal.Refus(chemin, "un objet", v); }
        static List<object> Liste(Dictionary<string, object> o, string chemin) { object v = ServiceLocal.Valeur(o, chemin); return v as List<object> ?? throw ServiceLocal.Refus(chemin, "un tableau", v); }
        static string Texte(Dictionary<string, object> o, string chemin) { object v = ServiceLocal.Valeur(o, chemin); return v is string t && t.Length > 0 ? t : throw ServiceLocal.Refus(chemin, "un texte non vide", v); }
        static float Reel(Dictionary<string, object> o, string chemin) => (float)ServiceLocal.Nombre(ServiceLocal.Valeur(o, chemin), chemin);
        static string[] Rangees(Dictionary<string, object> o, string chemin, bool vide = false)
        {
            var l = Liste(o, chemin); if (l.Count == 0 && !vide) throw new ServiceLocal.Refusee("clé " + chemin + " : au moins une rangée attendue");
            return l.ConvertAll(v => v as string ?? throw ServiceLocal.Refus(chemin, "des textes", v)).ToArray();
        }
        static IEnumerable<(Dictionary<string, object>, string)> Objets(Dictionary<string, object> o, string chemin)
        {
            var l = Liste(o, chemin);
            for (int i = 0; i < l.Count; i++) yield return (l[i] as Dictionary<string, object> ?? throw ServiceLocal.Refus(chemin + "[" + i + "]", "un objet", l[i]), chemin + "[" + i + "]");
        }
        static Vector2 Point(object v, string chemin) => v is List<object> p && p.Count >= 2 ? new Vector2((float)ServiceLocal.Nombre(p[0], chemin), (float)ServiceLocal.Nombre(p[1], chemin)) : throw ServiceLocal.Refus(chemin, "un point de deux nombres", v);
        static Vector2[] Points(Dictionary<string, object> o, string chemin)
        {
            var l = Liste(o, chemin); if (l.Count < 2) throw new ServiceLocal.Refusee("clé " + chemin + " : au moins deux points attendus");
            return l.ConvertAll(p => Point(p, chemin)).ToArray();
        }
        static Vector3[] Points3(Dictionary<string, object> o, string chemin)
        {
            var l = Liste(o, chemin); if (l.Count < 2) throw new ServiceLocal.Refusee("clé " + chemin + " : au moins deux points attendus");
            return l.ConvertAll(p => p is List<object> q && q.Count == 3 ? new Vector3((float)ServiceLocal.Nombre(q[0], chemin), (float)ServiceLocal.Nombre(q[1], chemin), (float)ServiceLocal.Nombre(q[2], chemin)) : throw ServiceLocal.Refus(chemin, "un point de trois nombres", p)).ToArray();
        }
    }
}
