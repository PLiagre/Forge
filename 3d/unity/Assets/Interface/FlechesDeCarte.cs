using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.UI;
namespace Forge.Interface
{
    // Ce que chaque lieu tenu a envoyé à son siège, et le dû du siège au suzerain, sur trente jours. Lecture seule : aucun kilo calculé.
    public sealed class FlechesDeCarte : MonoBehaviour
    {
        public const string RACINE = "Flèches de la carte", DU = "Flèche du dû", ENTETE = "Orange : prélevé vers votre siège. Violet : dû au suzerain.";
        public const float KG_PAR_KM = 50000f, EPAISSEUR_MIN_KM = 4f, EPAISSEUR_MAX_KM = 8f, PERIODE_S = 2f, HAUTEUR = 0.56f; // au-dessus du sol, où le ruban se pose
        // De près, la plus grosse flèche a cette largeur à l'écran, et les autres en proportion ; chacune part et s'arrête à `RETRAIT_PX` pixels de ses deux lieux.
        public const float EPAISSEUR_MAX_PX = 13f, RETRAIT_PX = 12f;
        public static readonly Color ORANGE = Color.HSVToRGB(0.07f, 0.74f, 0.86f), VIOLET = Color.HSVToRGB(0.8f, 0.55f, 0.62f);
        static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
        // La largeur d'une flèche : ce qui est envoyé, à l'échelle de la légende ; jamais sous `EPAISSEUR_MIN_KM`, qu'on ne verrait
        // pas de la vue sur la capitale ; rien d'envoyé, pas de flèche.
        public static float Epaisseur(double kg) => kg > 0 ? (float)Math.Min(EPAISSEUR_MAX_KM, Math.Max(EPAISSEUR_MIN_KM, kg / KG_PAR_KM)) : 0f;
        public Func<string, Lecture<ComptesDeMaison>> Lecteur;
        public string TexteLegende => ENTETE + lignesLieux + ligneDu; // lu par l'infobulle de la légende du mode Vivres, plus écrit sur la toile
        public bool Visibles => calques != null && calques.Mode == ModeDeCarte.Vivres; // calculées dans tous les modes, montrées en Vivres seulement
        public bool LectureEnVol => vol != null && !vol.IsCompleted;
        CarteDessinee carte; CabinetDeCarte cabinet; LieuxDeCarte lieux; CalquesCarte calques; Transform racine; string lignesLieux = "", ligneDu = "", duDe;
        readonly Dictionary<Color, Material> mats = new Dictionary<Color, Material>(); readonly Dictionary<string, RouteDeCarte> fleches = new Dictionary<string, RouteDeCarte>();
        Task<(string maison, Lecture<ComptesDeMaison> joueur, Lecture<ComptesDeMaison> suzerain)> vol; double prochaine;
        public void Installer(LieuxDeCarte vue) { carte = GetComponent<CarteDessinee>(); cabinet = GetComponent<CabinetDeCarte>(); calques = GetComponent<CalquesCarte>(); lieux = vue; lieux.Applique += Lieux; }
        void Update() => Pas(Time.realtimeSinceStartupAsDouble);
        void LateUpdate() { if (Visibles) SuivreLaVue(); }
        // Les flèches se règlent sur la vue du moment, une fois la caméra posée pour l'image.
        public void SuivreLaVue() { foreach (var fleche in fleches.Values) Suivre(fleche); }
        // La flèche de ce nom ; nulle si rien ne s'envoie sous ce nom.
        public RouteDeCarte FlecheDe(string nom) => fleches.TryGetValue(nom, out var fleche) ? fleche : null;
        void OnDestroy() { if (lieux != null) lieux.Applique -= Lieux; Retirer(_ => true); if (racine != null) Detruire(racine.gameObject); foreach (var m in mats.Values) Detruire(m); mats.Clear(); }
        // Les flèches des lieux suivent la réponse que la lecture des lieux vient d'appliquer : même lecture, même tick.
        void Lieux(string maison, IReadOnlyList<(long cell, LectureLieu lieu)> lus)
        {
            var garder = new HashSet<string> { DU }; var sb = new StringBuilder(); var h = cabinet != null && cabinet.Partie != null ? cabinet.Partie.Maison : null;
            var siege = maison != null && h != null && h.Presente && h.Donnees.Id == maison ? h.Donnees.Siege : null; Vector3? cible = siege != null && siege.Position is PointCarte ps ? carte.PositionSurLaCarte(ps, HAUTEUR) : null;
            if (maison != null && cible == null) sb.Append("\nAucune flèche vers le siège : ").Append(siege == null ? "maison non lue" : "siège hors carte" + Raison(h.Donnees));
            else if (maison != null) foreach (var (cell, lu) in lus) if (!lu.Presente || lu.Lieu.Lieux == null) sb.Append("\nAucune flèche d'une terre sans lieux lus : ").Append(TexteDuMonde.Absence(lu.Presente ? lu.Lieu.AbsenceDesLieux ?? "lieux non servis" : lu.Absence, cell.ToString(Inv))); else foreach (var l in lu.Lieu.Lieux)
            {
                if (l.Maitre != maison) continue; string c = cell.ToString(Inv) + "-" + l.Rang.ToString(Inv), flux = l.Flux != null ? TexteDuMonde.Masse(l.Flux.PreleveKg) : TexteDuMonde.Absence(l.AbsenceDesFlux ?? "flux non servis", cell.ToString(Inv));
                if (cell == siege.CellId && l.Rang == siege.Rang) { sb.Append('\n').Append(siege.Nom).Append(" : ").Append(flux).Append(l.Flux != null ? " prélevés sur place, sans flèche" : ""); continue; }
                Vector3? source = l.Position is PointCarte p ? carte.PositionSurLaCarte(p, HAUTEUR) : null; sb.Append('\n').Append(LieuxDeCarte.Tenue(lu.Lieu, l)).Append(" → ").Append(siege.Nom).Append(" : ");
                if (l.Flux == null || source == null) sb.Append(l.Flux == null ? flux : "point absent"); else sb.Append(flux).Append(Fleche("Flèche " + c, source.Value, cible.Value, l.Flux.PreleveKg, ORANGE, garder));
            }
            Retirer(n => !garder.Contains(n)); lignesLieux = sb.ToString();
        }
        // Le dû a sa propre lecture, hors du fil principal : les comptes du joueur, puis ceux de son suzerain pour son siège.
        public void Pas(double t)
        {
            if (racine != null) racine.gameObject.SetActive(Visibles); string id = Maison(); if (id != duDe) { duDe = id; Retirer(n => n == DU); ligneDu = ""; }
            if (vol != null && vol.IsCompleted) { var fini = vol; vol = null; if (id != null && !fini.IsFaulted && fini.Result.maison == id) Du(id, fini.Result.joueur, fini.Result.suzerain); }
            if (vol != null || id == null || t < prochaine || carte == null || carte.PositionSurLaCarte(default, 0f) == null) return;
            var lire = Lecteur ?? Lire; prochaine = t + PERIODE_S; string maison = id;
            vol = Task.Run(() => { var j = SansFaute(lire, maison); return (maison, j, j.Presente && j.Donnees.Suzerain != null ? SansFaute(lire, j.Donnees.Suzerain) : null); });
        }
        void Du(string maison, Lecture<ComptesDeMaison> j, Lecture<ComptesDeMaison> s)
        {
            var garder = new HashSet<string>(); var siege = j.Presente ? j.Donnees.Maison.Siege : null; var haut = s != null && s.Presente ? s.Donnees.Maison.Siege : null; string cause = null;
            Vector3? a = siege?.Position is PointCarte pa ? carte.PositionSurLaCarte(pa, HAUTEUR) : null, b = haut?.Position is PointCarte pb ? carte.PositionSurLaCarte(pb, HAUTEUR) : null;
            if (!j.Presente) cause = "lecture refusée : " + TexteDuMonde.Absence(j.Absence, maison); else if (j.Donnees.Suzerain == null) cause = "sans suzerain : aucun dû"; else if (!s.Presente) cause = "suzerain non lu : " + TexteDuMonde.Absence(s.Absence, j.Donnees.Suzerain);
            else if (a == null) cause = "votre siège hors carte" + Raison(j.Donnees.Maison); else if (b == null) cause = "siège du suzerain hors carte" + Raison(s.Donnees.Maison);
            ligneDu = cause != null ? "\nDû au suzerain : " + cause : "\n" + siege.Nom + " → " + haut.Nom + " : " + TexteDuMonde.Masse(j.Donnees.Flux.DuEnvoyeKg) + " de dû" + Fleche(DU, a.Value, b.Value, j.Donnees.Flux.DuEnvoyeKg, VIOLET, garder);
            Retirer(n => n == DU && !garder.Contains(n));
        }
        static string Raison(MaisonLue m) => m.Absents.TryGetValue("siege", out var r) ? " : " + TexteDuMonde.Absence(r, m.Id) : "";
        // Un trait fléché du lieu au siège, large de l'épaisseur sur le sol, et de près de sa part de `EPAISSEUR_MAX_PX` à l'écran.
        string Fleche(string nom, Vector3 a, Vector3 b, double kg, Color couleur, HashSet<string> garder)
        {
            a.y = b.y = 0f; float w = Epaisseur(kg); if (Vector3.Distance(a, b) <= ReperesDeDepart.DIAMETRE_BORD_KM) return " (trop près du siège : pas de flèche)"; if (!(w > 0f)) return "";
            if (racine == null) { racine = new GameObject(RACINE).transform; racine.SetParent(transform, false); racine.gameObject.SetActive(Visibles); }
            garder.Add(nom); if (!fleches.TryGetValue(nom, out var fleche)) fleches.Add(nom, fleche = new RouteDeCarte(carte, racine, nom, HAUTEUR, 0f, RETRAIT_PX, RETRAIT_PX, SocleInterface.Couleur("encre")));
            fleche.AuPlusKm = w; fleche.LargeurPx = EPAISSEUR_MAX_PX * w / EPAISSEUR_MAX_KM; fleche.Poser(Vector3.zero, new[] { a, b }, Mat(couleur)); Suivre(fleche); return "";
        }
        void Suivre(RouteDeCarte fleche)
        {
            if (!fleche.Montree || carte.camera == null) return; carte.Sol?.Regler(carte.camera); fleche.Suivre(carte.camera, CouvertPar(fleche.Point(0f)), CouvertPar(fleche.Point(fleche.Longueur)));
        }
        // Ce que couvre du sol le bourg dessiné là, en km ; zéro là où la vue n'en montre aucun.
        float CouvertPar(Vector2 place) => carte.BourgDessineEn(place.x, place.y) is (PlanDeBourg _, float rayon) ? rayon : 0f;
        void Retirer(Func<string, bool> quoi) { foreach (string nom in new List<string>(fleches.Keys)) if (quoi(nom)) { Detruire(fleches[nom].Maillage); Detruire(fleches[nom].Objet.gameObject); fleches.Remove(nom); } }
        string Maison() { var p = cabinet != null ? cabinet.Partie : null; var m = p != null ? p.Monde : null; var h = p != null ? p.Maison : null; return m == null || !m.Presente || string.IsNullOrEmpty(m.Donnees.MaisonDuJoueur) || h == null || !h.Presente || h.Donnees.Id != m.Donnees.MaisonDuJoueur ? null : h.Donnees.Id; }
        Lecture<ComptesDeMaison> Lire(string id) { using (var c = new ClientMaison(carte.port, ClientDeparts.DelaiMinimal)) return c.LireComptes(id); }
        static Lecture<ComptesDeMaison> SansFaute(Func<string, Lecture<ComptesDeMaison>> lire, string id) { try { return lire(id) ?? Lecture<ComptesDeMaison>.Absent("maison " + id + " : aucune réponse"); } catch (Exception e) { return Lecture<ComptesDeMaison>.Absent("maison " + id + " : " + e.GetBaseException().Message); } }
        Material Mat(Color couleur) { if (!mats.TryGetValue(couleur, out var mat)) { mat = FormesDeCarte.Matiere(couleur); mats.Add(couleur, mat); } return mat; }
        static void Detruire(UnityEngine.Object o) { if (o == null) return; if (Application.isPlaying) UnityEngine.Object.Destroy(o); else DestroyImmediate(o); }
    }
}
