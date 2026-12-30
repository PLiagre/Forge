using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Les batailles sur la carte, à l'écran, au-dessus de l'endroit où elles se livrent : un fanion rouge pour celle qui attend le joueur, une petite plaque pour celles des derniers
    // jours, les siennes comme celles des autres. Un signe garde sa taille à toute distance ; de très loin, seul le fanion reste. Celui qui est sous la souris s'éclaire.
    public sealed class SignesDeBataille
    {
        public const string NOM = "Signe de bataille"; public const long JOURS = 10; public const float COTE = 28;
        const float ICONE = 20, ICONE_DU_FANION = 30, AU_DESSUS = 30, ENTRE = 3, DE_TRES_LOIN = .5f;

        sealed class Signe { internal RectTransform Cadre; internal Image Fond, Eclat; internal RawImage Icone; internal string Montree; internal Plaque Habit; }
        readonly List<(EngagementLu bataille, string icone)> montrees = new List<(EngagementLu, string)>(); readonly List<Signe> signes = new List<Signe>(); readonly List<(long bataille, Rect place)> places = new List<(long, Rect)>(); readonly List<Vector3> armees = new List<Vector3>(); readonly List<Rect> occupees = new List<Rect>();

        // La bataille sous la souris, donnée par l'écran.
        public long? SousLaSouris;
        // Les signes montrés à la dernière image, en pixels de l'écran ; et celui qui est sous ce point.
        public IReadOnlyList<(long bataille, Rect place)> Places => places;
        public long? Sous(Vector2 ecran) { foreach (var (bataille, place) in places) if (place.Contains(ecran)) return bataille; return null; }

        // Celle qui attend, puis celles livrées depuis `JOURS` jours au plus, de la plus neuve à la plus ancienne ; de plusieurs au même endroit, la première.
        public void Lire(EtatDuPays e)
        {
            montrees.Clear(); if (e.Affaires == null) return; var prises = new HashSet<(long, long)>();
            foreach (var b in e.Affaires.Batailles.Where(b => b.Retient || b.Issue != null && e.Tick - b.Tick <= JOURS).OrderByDescending(b => b.Retient).ThenByDescending(b => b.Tick).ThenByDescending(b => b.Identifiant))
                if (prises.Add((b.CellId, b.Rang))) { int issue = MotsDeLaGuerre.Issue(e, b); montrees.Add((b, b.Retient || issue != 0 ? MotsDeLaGuerre.Signe(issue) : MotsDeLaGuerre.MELEE)); }
        }

        // Pose les signes dans cette vue, chacun monté au-dessus des armées et des plaques déjà là. `prises` : les places tenues à l'écran, où les signes ajoutent la leur pour que
        // les noms de la carte s'écrivent autour d'eux. `k` : la taille de l'écran rapportée à celle de référence.
        internal void Poser(Transform toile, CarteDessinee carte, CarteDeLaGuerre guerre, float k, List<Rect> prises)
        {
            places.Clear(); int n = 0; var camera = carte.camera;
            if (montrees.Count > 0) { armees.Clear(); guerre.PlacesDesArmees(camera, armees); occupees.Clear(); occupees.AddRange(prises); foreach (var a in armees) occupees.Add(new Rect(a.x - a.z, a.y - a.z, 2 * a.z, 2 * a.z)); }
            foreach (var (b, icone) in montrees)
            {
                if (!b.Retient && guerre.DeTresLoin >= DE_TRES_LOIN || !(carte.PositionSurLaCarte(b.Point, 0f) is Vector3 sol)) continue; Vector3 ici = camera.WorldToScreenPoint(carte.transform.TransformPoint(sol)); if (ici.z <= camera.nearClipPlane) continue;
                Vector2 taille = (b.Retient ? MatieresCabinet.FANION : new Vector2(COTE, COTE)) * k; var place = new Rect(Mathf.Round(ici.x - taille.x / 2), Mathf.Round(ici.y + AU_DESSUS * k), taille.x, taille.y);
                // Chaque place prise le fait monter juste au-dessus d'elle : il n'y revient jamais.
                for (int i = 0; i < occupees.Count; i++) if (occupees[i].Overlaps(place)) { place.y = Mathf.Ceil(occupees[i].yMax + ENTRE * k); i = -1; }
                Montrer(Prendre(toile, n++), b, icone, place, k, camera); places.Add((b.Identifiant, place)); prises.Add(place); occupees.Add(place);
            }
            for (int i = n; i < signes.Count; i++) if (signes[i].Cadre.gameObject.activeSelf) signes[i].Cadre.gameObject.SetActive(false);
        }

        void Montrer(Signe s, EngagementLu b, string icone, Rect place, float k, Camera camera)
        {
            bool dessous = SousLaSouris == b.Identifiant; var habit = b.Retient ? Plaque.FanionDanger : dessous ? Plaque.Choisi : Plaque.Infobulle; s.Cadre.anchoredPosition = place.center - camera.pixelRect.min; s.Cadre.sizeDelta = place.size;
            if (s.Habit != habit || s.Fond.sprite == null) { s.Habit = habit; s.Fond.sprite = MatieresCabinet.De(habit); s.Fond.type = b.Retient ? Image.Type.Simple : Image.Type.Sliced; } if (s.Montree != icone) { s.Montree = icone; s.Icone.texture = SocleInterface.Planche(icone); }
            if (s.Eclat.enabled != (b.Retient && dessous)) s.Eclat.enabled = b.Retient && dessous; float cote = (b.Retient ? ICONE_DU_FANION : ICONE) * k; s.Icone.rectTransform.sizeDelta = new Vector2(cote, cote); s.Icone.rectTransform.anchoredPosition = new Vector2(0, b.Retient ? 4 * k : 0);
        }

        Signe Prendre(Transform toile, int i)
        {
            if (i == signes.Count)
            {
                var s = new Signe { Cadre = SocleInterface.Cadre(toile, NOM, 0, 0, 0, 0) }; s.Cadre.anchorMin = s.Cadre.anchorMax = Vector2.zero; s.Cadre.pivot = Pieces.CENTRE; s.Fond = Pieces.Habiller(s.Cadre, Plaque.Infobulle); s.Eclat = Pieces.Habiller(Pieces.Couvrir(s.Cadre, "Éclat"), Plaque.FanionSurvol); s.Eclat.type = Image.Type.Simple; s.Eclat.enabled = false;
                s.Icone = SocleInterface.Icone(s.Cadre, MotsDeLaGuerre.MELEE, 0, 0, ICONE); s.Montree = MotsDeLaGuerre.MELEE; s.Icone.rectTransform.anchorMin = s.Icone.rectTransform.anchorMax = s.Icone.rectTransform.pivot = Pieces.CENTRE; s.Habit = Plaque.Infobulle; signes.Add(s);
            }
            if (!signes[i].Cadre.gameObject.activeSelf) signes[i].Cadre.gameObject.SetActive(true); return signes[i];
        }
    }
}
