using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Les noms de l'atlas sur la carte : les mers, les régions et les fleuves, en italique, tels que `/atlas` les sert, lus une fois
    // hors du fil principal ; les eaux elles-mêmes se dessinent dans le sol (`SolDeCarte`). Le corps d'un nom suit sa sorte, une mer plus grande qu'une
    // région, une région plus grande qu'un fleuve : la règle des noms (`NomsCourbes`) lit donc de loin les mers, de plus près
    // les régions, et les fleuves de près. Un nom de l'atlas ne s'écrit pas sur un nom de pays lisible, ni sur un nom de
    // l'atlas plus important déjà montré, ni sur une ville ou le nom d'une capitale : il se range au-dessus ou au-dessous de sa place, ou se tait ; ceux qu'il montre
    // réservent leur place, et un nom de ville ne s'écrit pas dessus. Un nom dont la place est au-delà de la carte ne s'écrit pas.
    // Rien n'est calculé du monde : les places sont celles servies.
    public sealed class AtlasDeCarte : MonoBehaviour
    {
        public const string RACINE = "Atlas de la carte";
        public const string MER = "mer", REGION = "region", FLEUVE = "fleuve";
        // Le corps des noms, en km de la carte, selon leur sorte.
        public const float CORPS_DE_MER_KM = 55f, CORPS_DE_REGION_KM = 26f, CORPS_DE_FLEUVE_KM = 15f;
        // La portion presque droite d'un cours qui porte son nom : aucun de ses points ne s'écarte de sa corde de plus de
        // cette part de sa longueur. Le nom se tient à côté du trait, décalé de `ECART_DU_NOM` corps vers le haut des lettres.
        public const float DROIT = 0.12f, ECART_DU_NOM = 0.75f;
        // Où un nom se range quand sa place est prise, dans l'ordre, en corps vers le haut de ses lettres ; un fleuve passe de l'autre côté de son trait. Une mer ne vient pas sur la terre.
        static readonly float[] RANGS = { 0f, 0.8f, -0.8f, 1.5f, -1.5f }, RANGS_D_UN_FLEUVE = { 0f, -2f * ECART_DU_NOM }; const float RANG_LE_PLUS_LOIN = 1.5f;
        // Une lecture échouée se retente après ce délai.
        public const double REPRISE_S = 5;
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

        public Func<Lecture<AtlasLu>> LecteurAtlas;
        public AtlasLu Atlas { get; private set; }
        public string Absence { get; private set; }
        public NomsCourbes Ecriture => ecriture;
        public bool LectureEnVol => vol != null && !vol.IsCompleted;
        // Les noms posés, des mers aux fleuves.
        public IReadOnlyList<NomCourbe> Noms => ecriture != null ? ecriture.Noms : (IReadOnlyList<NomCourbe>)new NomCourbe[0];
        // La sorte d'un nom posé (`MER`, `REGION` ou `FLEUVE`).
        public string SorteDe(NomCourbe nom) => nom != null && sortes.TryGetValue(nom.Pays, out string sorte) ? sorte : null;

        CarteDessinee carte; CarteDeLaGuerre guerre; CalquesCarte calques; VillesDeCarte villes; NomsCourbes ecriture;
        Task<Lecture<AtlasLu>> vol; double reprise; bool dessine;
        readonly Dictionary<string, string> sortes = new Dictionary<string, string>();
        readonly List<Rect> prises = new List<Rect>(), proches = new List<Rect>(), lettres = new List<Rect>(); readonly HashSet<string> lisibles = new HashSet<string>();

        public void Installer(CarteDeLaGuerre guerre = null) { carte = GetComponent<CarteDessinee>(); this.guerre = guerre; }
        // Les noms des capitales montrés par les calques : un nom de l'atlas ne s'écrit pas dessus.
        public void Eviter(CalquesCarte calques) { this.calques = calques; }
        void Update() => Pas(Time.realtimeSinceStartupAsDouble);
        void LateUpdate() => SuivreLaVue();
        void OnDestroy() { ecriture?.Dispose(); ecriture = null; }

        // Lit l'atlas une fois, puis le dessine dès que la carte est posée.
        public void Pas(double maintenant)
        {
            if (carte == null) return;
            if (vol != null && vol.IsCompleted)
            {
                var fini = vol; vol = null;
                Lecture<AtlasLu> lu = fini.Status == TaskStatus.RanToCompletion && fini.Result != null ? fini.Result : Lecture<AtlasLu>.Absent("atlas : " + (fini.Exception?.GetBaseException().Message ?? "aucune lecture rendue"));
                if (lu.Presente) { Atlas = lu.Donnees; Absence = null; } else { Absence = lu.Absence; reprise = maintenant + REPRISE_S; }
            }
            if (Atlas == null && vol == null && maintenant >= reprise)
            {
                var lire = LecteurAtlas ?? Lire;
                vol = Task.Run(() => { try { return lire() ?? Lecture<AtlasLu>.Absent("atlas : aucune lecture rendue"); } catch (Exception e) { return Lecture<AtlasLu>.Absent("atlas : " + e.GetBaseException().Message); } });
            }
            if (Atlas != null && !dessine && carte.Terrain != null && carte.PositionSurLaCarte(default, 0f) != null) Dessiner();
        }
        Lecture<AtlasLu> Lire() { using (var c = new ClientAtlas(carte.port, DELAI)) return c.Lire(); }

        void Dessiner()
        {
            dessine = true; sortes.Clear();
            ecriture = new NomsCourbes(transform, SocleInterface.Police(titre: true), SocleInterface.Couleur("encre"), SocleInterface.Couleur("papier"), p => carte.SurLeSol(p.x, p.y, NomsCourbes.HAUTEUR));
            ecriture.Racine.name = RACINE;
            var noms = new List<(string, string, Vector2, Vector2, float, StyleDeNom)>();
            void Nommer(string sorte, string nom, Vector2 centre, Vector2 axe, float corps) { string id = sorte + " " + nom; sortes[id] = sorte; noms.Add((id, nom, centre, axe, corps, StyleDeNom.Italique)); }
            foreach (NomDeLAtlas mer in Atlas.Mers) if (PlaceMontree(mer.Point) is Vector2 p) Nommer(MER, mer.Nom, p, Vector2.right, CORPS_DE_MER_KM);
            foreach (NomDeLAtlas region in Atlas.Regions) if (PlaceMontree(region.Point) is Vector2 p) Nommer(REGION, region.Nom, p, Vector2.right, CORPS_DE_REGION_KM);
            foreach (FleuveDeLAtlas fleuve in Atlas.Fleuves)
            {
                var cours = new List<IReadOnlyList<Vector2>>();
                foreach (var ligne in fleuve.Lignes)
                {
                    var points = ligne.Select(Place).Where(p => p.HasValue).Select(p => p.Value).ToList(); if (points.Count < 2) continue;
                    cours.Add(points);
                }
                if (PortionDroite(cours) is (Vector2 a, Vector2 b))
                {
                    Vector2 axe = (b - a).normalized; if (axe.x < 0f) axe = -axe;
                    Nommer(FLEUVE, fleuve.Nom, (a + b) / 2f + new Vector2(-axe.y, axe.x) * (ECART_DU_NOM * CORPS_DE_FLEUVE_KM), axe, CORPS_DE_FLEUVE_KM);
                }
            }
            ecriture.Ecrire(noms);
            SuivreLaVue();
        }
        Vector2? Place(PointCarte point) => carte.PositionSurLaCarte(point, 0f) is Vector3 v ? new Vector2(v.x, v.z) : (Vector2?)null;
        // La même, si la carte la montre : au-delà d'une coupe, il n'y a que du papier, et rien ne s'y nomme.
        Vector2? PlaceMontree(PointCarte point) => Place(point) is Vector2 p && !carte.Terrain.HorsCarteEn(p.x, p.y) ? p : (Vector2?)null;

        // La plus longue corde d'un cours dont aucun point intermédiaire ne s'écarte de plus de `DROIT` de sa longueur ; null pour un cours vide.
        public static (Vector2, Vector2)? PortionDroite(IEnumerable<IReadOnlyList<Vector2>> cours)
        {
            (Vector2, Vector2)? meilleure = null; float longueur = 0f;
            foreach (var points in cours)
                for (int i = 0; i < points.Count; i++)
                    for (int j = i + 1; j < points.Count; j++)
                    {
                        Vector2 a = points[i], b = points[j]; float corde = (b - a).magnitude; if (corde <= longueur) continue;
                        bool droite = true; Vector2 sens = (b - a) / corde;
                        for (int k = i + 1; k < j && droite; k++) { Vector2 d = points[k] - a; droite = Mathf.Abs(d.x * sens.y - d.y * sens.x) <= DROIT * corde; }
                        if (droite) { meilleure = (a, b); longueur = corde; }
                    }
            return meilleure;
        }

        // Règle les noms sur la vue, des mers aux fleuves : un nom qui tomberait sur un nom de pays lisible, sur une ville montrée, sur le nom d'une capitale, ou sur un nom plus
        // important déjà montré se range à la première place libre, la sienne d'abord s'il la tient déjà ; sans place, il se masque. Les places sont celles de l'image d'avant. Un nom trop petit ou
        // trop grand pour se lire à cette hauteur ne cherche rien.
        public void SuivreLaVue()
        {
            if (ecriture == null || carte == null || carte.camera == null) return;
            Camera camera = carte.camera; carte.Sol?.Regler(camera); Regard regard = ecriture.Regarder(camera);
            prises.Clear(); guerre?.ReserverLesNoms(camera, prises); if (calques != null) prises.AddRange(calques.PlacesDesCapitales);
            if (villes == null) villes = GetComponent<VillesDeCarte>(); if (villes != null) { prises.AddRange(villes.EmprisesDesCapitales); prises.AddRange(villes.EmprisesDesVilles); }
            // Une région qui porte le nom d'un pays lisible le redirait : elle se tait.
            lisibles.Clear(); if (guerre != null && guerre.NomsMontres) { Relever(guerre.NomsDesPays); Relever(guerre.NomsDesRoyaumes); }
            // De près, la terre montre ses fleuves et ses lieux : leurs noms de loin s'effacent, ceux des mers restent.
            float reste = carte.Sol == null ? 1f : 1f - carte.Sol.DePres;
            IReadOnlyList<NomCourbe> noms = ecriture.Noms;
            for (int i = 0; i < noms.Count; i++)
            {
                NomCourbe nom = noms[i]; string sorte = SorteDe(nom); nom.Reste = sorte == MER ? 1f : reste; if (nom.Reste <= 0f || NomsCourbes.Opacite(ecriture.CorpsALEcran(regard, nom), regard.Hauteur) <= 0f) { nom.Masque = false; continue; }
                bool masque = sorte == REGION && lisibles.Contains(nom.Texte) || !Ranger(regard, nom, sorte);
                nom.Masque = masque;
                if (!masque && nom.Reste * NomsCourbes.Opacite(nom.CorpsPx, regard.Hauteur) >= NomsCourbes.OPACITE_QUI_RESERVE) prises.AddRange(lettres);
            }
            ecriture.Suivre(camera);
        }
        void Relever(IReadOnlyList<NomCourbe> noms) { for (int i = 0; i < noms.Count; i++) if (noms[i].Opacite > 0f) lisibles.Add(noms[i].Texte); }
        // Met un nom à sa première place libre, celle qu'il tient d'abord, et laisse dans `lettres` ce que ses lettres y prennent ; faux si aucune ne l'est.
        bool Ranger(in Regard regard, NomCourbe nom, string sorte)
        {
            // Seules comptent les places que ses lettres atteindraient en passant d'un rang à l'autre, si loin qu'ils soient.
            float loin = 2f * RANG_LE_PLUS_LOIN * nom.CorpsPx; Rect boite = ecriture.Boite(regard, nom); boite = Rect.MinMaxRect(boite.xMin - loin, boite.yMin - loin, boite.xMax + loin, boite.yMax + loin);
            proches.Clear(); for (int i = 0; i < prises.Count; i++) if (prises[i].Overlaps(boite)) proches.Add(prises[i]);
            float tenue = nom.Decalage; if (Libre(regard, nom, tenue)) return true;
            foreach (float rang in sorte == FLEUVE ? RANGS_D_UN_FLEUVE : RANGS) { float km = rang * nom.Corps; if (km != tenue && Libre(regard, nom, km) && (km == 0f || sorte != MER || EnMer(nom, km))) { ecriture.Decaler(nom, km); return true; } }
            return false;
        }
        bool Libre(in Regard regard, NomCourbe nom, float km) { lettres.Clear(); return ecriture.Places(regard, nom, lettres, km - nom.Decalage, proches); }
        // Aucune lettre de ce nom n'y serait sur la terre.
        bool EnMer(NomCourbe nom, float km) { Vector2 enTravers = nom.Trace.Travers * (km - nom.Decalage); var lettres = nom.Compose.Lettres; for (int i = 0; i < lettres.Count; i++) if (carte.Terrain.LieuEn(lettres[i].Point.x + enTravers.x, lettres[i].Point.y + enTravers.y) != 0) return false; return true; }
    }
}
