using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Forge.Pont;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Les villes que la carte sert, chacune une ville en miniature debout à sa place (`VignettesDeCarte`) : une église et ses maisons, une ville close ou une cité
    // selon ses habitants servis, sur une échelle logarithmique entre la moins et la plus peuplée des villes servies ; bâtie à la façon de sa terre, d'après son climat et
    // son culte. Un siège de `/atlas`, dont les habitants ne sont pas servis, est un château. Rien d'autre ne s'y lit : ni maître, ni richesse. Une miniature garde sa taille à l'écran
    // (`COTES_PX`), un peu moindre de très loin (`Recul`) ; et le nom de la ville, posé par la carte, se range juste sous elle, à `MARGE_DU_NOM_PX` pixels de son pied. Quand la vue recule et
    // qu'une ville, son écu ou son nom en recouvriraient une autre à l'écran, la moins peuplée des deux se cache, avec son nom, et revient quand la vue s'approche. Sur la carte de la
    // population, chacune cède la place à un disque d'encre à la mesure de ses habitants servis (`RayonDuDisque`).
    // La capitale de chaque pays qui tient une terre est plus grande, et porte l'écu de ce pays contre son mur : ses armes servies, ou un écu uni à la couleur que la carte lui
    // donne. Elle se lit dans les réponses du monde : la maison du pays (`/terres`) a son siège servi (`/jouables`, un nom et une cellule), qui est la ville de ce nom dans
    // cette cellule, ou la seule ville de ce nom sur la carte, sinon le siège de cette maison dans `/atlas`, où une miniature nommée est posée. Les capitales passent
    // avant les autres villes, et celles des pays souverains avant celles de leurs vassaux ; et devant les noms des pays, qui s'écartent de leur place
    // (`PlacesDesCapitales`), sauf de très loin, où un royaume sans autre place pour son nom fait effacer celle qui le couvre. Un siège introuvable ne se devine pas : il se déclare.
    // Une miniature montrée répond au survol et au clic sur tout le sol qu'elle couvre, même là où elle déborde sur la mer : elle
    // ancre sur la carte le lieu de sa cellule (`CarteDessinee.Ancrer`), au rayon qu'elle a à l'écran.
    public sealed class VillesDeCarte : MonoBehaviour
    {
        public const string RACINE = "Figurines des villes", NOMS = "Villes de la carte", CAPITALES = "Capitales de l'atlas", ECU = "Écu";
        // `SERRE` : ce qu'une miniature laisse mordre de chaque côté, en part du sien ; `LARGEUR_D_UNE_LETTRE` : ce qu'une lettre d'un nom prend, en corps. `RECOUVREMENT` : celui de deux disques.
        public const float MARGE_DU_NOM_PX = 9f, RECOUVREMENT = 0.25f, SERRE = 0.07f, LARGEUR_D_UNE_LETTRE = 0.56f;
        // Le côté d'une miniature sur un écran de `CalquesCarte.ECRAN_DE_REFERENCE_PX` pixels de haut, par taille ; de combien une capitale est plus grande ; et ce que
        // son côté garde de très loin, où les capitales se serrent : tout sous `RECUL_DE` km par pixel, `PART_DE_LOIN` au-delà de `RECUL_A`.
        static readonly float[] COTES_PX = { 0f, 50f, 56f, 64f, 56f };
        public const float CAPITALE_PLUS_GRANDE = 1.14f, PART_DE_LOIN = 0.78f, RECUL_DE = 0.9f, RECUL_A = 2f;
        // De loin on lit les pays, de près les villes : au-delà de `KM_PAR_PIXEL_DES_VILLES` km par pixel au point visé, seules les capitales se montrent, et au-delà de
        // `KM_PAR_PIXEL_DES_VASSAUX`, celles des pays sans suzerain et du pays du joueur ; les autres reviennent, avec leur nom, quand la vue s'approche.
        public const float KM_PAR_PIXEL_DES_VILLES = 1.1f, KM_PAR_PIXEL_DES_VASSAUX = 1.5f;
        // Un siège de l'atlas : ses habitants ne sont pas servis, il passe pour la plus petite ville.
        public const int TAILLE_D_UN_SIEGE = 1;
        // Sur la carte de la population (`CalquesCarte.Mode`), chaque ville est un disque d'encre dont l'aire suit ses habitants servis,
        // à la même mesure pour toutes : `HABITANTS_PAR_KM2_DU_DISQUE` habitants par km² de disque, jamais sous `RAYON_MIN_DU_DISQUE_KM`
        // ni sous `MIN_PX_D_UN_DISQUE` pixels de large.
        public const double HABITANTS_PAR_KM2_DU_DISQUE = 500; public const float RAYON_MIN_DU_DISQUE_KM = 0.5f, MIN_PX_D_UN_DISQUE = 5f;
        public static float RayonDuDisque(long habitants) => Mathf.Max(RAYON_MIN_DU_DISQUE_KM, (float)Math.Sqrt(Math.Max(0, habitants) / HABITANTS_PAR_KM2_DU_DISQUE / Math.PI));
        // Ce que la vue proche a effacé des miniatures, de 0 (rien) à 1 (elles ne se voient plus).
        public float Efface { get; private set; }
        // Ce qui reste du nom des villes en miniature : il se tait avant que ceux des lieux dessinés paraissent.
        public float ForceDesNoms => Mathf.InverseLerp(NomsDesLieux.PARAIT, 0.15f, Efface);
        // Les villes se montrent-elles en disques (la carte de la population), ou en miniatures.
        public bool EnDisques { get; private set; }
        Mesh disque; VignettesDeCarte vignettes; Func<ArmesLues> armes; readonly List<Vector3> reservees = new List<Vector3>();
        CarteDessinee carte; Transform racine, racineDesCapitales; Material matiere; MaterialPropertyBlock bloc;
        readonly List<Posee> posees = new List<Posee>(); readonly List<UnityEngine.Object> crees = new List<UnityEngine.Object>();
        Func<JouablesLus> jouables; CarteDeLaGuerre guerre; AtlasDeCarte atlas; string signature; readonly List<Posee> libres = new List<Posee>(); readonly HashSet<TextMesh> nomsDesCapitales = new HashSet<TextMesh>();
        // Ce dont les capitales ont été lues la dernière fois : tant que ce sont les mêmes lectures, elles ne se relisent pas.
        (TerresDeLaCarte terres, JouablesLus jouables, AtlasLu atlas, string absence) lues;
        readonly List<(string pays, string nom, string raison)> introuvables = new List<(string, string, string)>();
        sealed class Posee
        {
            // `Centre` : le milieu de ce qu'elle couvre sur le sol, au nord de son pied ; `CotePx`, `CoteKm` : le côté de son image. `Libre` : elle a sa place parmi les villes ;
            // `Montree` : et aucun nom de royaume ne la prend.
            public Transform Figurine, Nom; public TextMesh Texte; public MeshRenderer Ecu; public Vector3 Pied, Centre, PlaceDuNom; public int Taille, Facon; public long Habitants; public Vector2 Ecran; public Rect Corps, Dessous; public float RayonPx, RayonKm, CotePx, CoteKm, Echelle; public bool Libre, Montree;
            public long CellId; public string Ville; public int Rang; public bool DeLAtlas, Souveraine; public Texture Armes; public (ArmesLues lues, string pays, Color couleur) ArmeDe; public readonly List<string> Pays = new List<string>();
            public bool Capitale => Pays.Count > 0;
            public int Forme => DeLAtlas ? VignettesDeCarte.CHATEAU : Taille;
        }

        public int Posees => posees.Count;
        // Chaque ville posée : son nom, le milieu et le rayon de ce qu'elle couvre sur le sol, en km locaux, et si elle se montre.
        public IReadOnlyList<(string ville, Vector3 centre, float rayonKm, bool montree)> Figurines => posees.Select(p => (p.Ville, p.Centre, p.RayonKm, p.Montree)).ToList();
        public int Montrees { get; private set; }
        // Change quand des textes posés arrivent ou partent (les noms des sièges de l'atlas) : les calques les relèvent alors.
        public int VersionDesTextes { get; private set; }
        // Les capitales posées : le nom, la place en km locaux, les pays qui y tiennent leur siège, son texte posé et sa figurine.
        public IReadOnlyList<(string nom, Vector3 pied, IReadOnlyList<string> pays, TextMesh texte, Transform figurine)> Capitales =>
            posees.Where(p => p.Capitale).Select(p => (p.Ville, p.Pied, (IReadOnlyList<string>)p.Pays, p.Texte, p.Figurine)).ToList();
        // Les pays tenants dont le siège ne se place pas, avec la raison.
        public IReadOnlyList<(string pays, string nom, string raison)> Introuvables => introuvables;
        public bool EstCapitale(TextMesh texte) => texte != null && nomsDesCapitales.Contains(texte);
        // Les places à l'écran, en pixels, des capitales montrées à la dernière image : leur figurine, et l'étiquette de leur nom au
        // sud d'elle, à la place et à la taille où les calques la posent (`CalquesCarte.EtiquetteDe`), montrée ou non. Un nom de pays
        // ne s'écrit pas dessus : la capitale passe devant lui.
        public IReadOnlyList<Rect> EmprisesDesCapitales => emprises;
        // Celles de toutes les capitales qui y ont leur place, même effacées devant le nom d'un royaume (`CarteDeLaGuerre.LettresImposees`) : ce que les noms évitent ne dépend pas d'eux.
        public IReadOnlyList<Rect> PlacesDesCapitales => places;
        // Celles des autres villes montrées : leur miniature seule. Un nom de l'atlas ne s'écrit pas dessous.
        public IReadOnlyList<Rect> EmprisesDesVilles => autres;
        readonly List<Rect> emprises = new List<Rect>(), places = new List<Rect>(), autres = new List<Rect>(); readonly Dictionary<Text, (string texte, int points, float largeur)> largeurs = new Dictionary<Text, (string, int, float)>(); CalquesCarte calques;
        // La phrase de la légende sur les sièges introuvables ; nulle quand toutes les capitales sont posées.
        public string TexteLegende => introuvables.Count == 0 ? null
            : "Capitales non placées, faute de siège servi sur la carte : " + introuvables.Count + " pays ("  + string.Join(", ", introuvables.Select(i => i.nom).Take(6)) + (introuvables.Count > 6 ? "…" : "") + ").";

        public void Installer() { carte = GetComponent<CarteDessinee>(); }
        // Les pays jouables (le siège de chaque maison), les pays des terres et l'atlas, d'où se lisent les capitales.
        // `armes` : les armes servies des pays ; sans elles, chaque écu est uni.
        public void Brancher(Func<JouablesLus> jouables, CarteDeLaGuerre guerre, AtlasDeCarte atlas, Func<ArmesLues> armes = null) { this.jouables = jouables; this.guerre = guerre; this.atlas = atlas; this.armes = armes; signature = null; lues = default; }
        void LateUpdate() => Pas();
        void OnDestroy() { if (carte != null) foreach (Posee p in posees) carte.Desancrer(p); foreach (var o in crees) Detruire(o); crees.Clear(); posees.Clear(); vignettes?.Dispose(); vignettes = null; }

        // La taille d'une ville de ce nombre d'habitants, de 1 à `VignettesDeCarte.TAILLE_MAX`, entre la moins et la plus
        // peuplée des villes servies, sur une échelle logarithmique ; celle du milieu quand toutes ont les mêmes habitants.
        public static int Taille(long habitants, long moins, long plus)
        {
            if (plus <= moins) return 2;
            // De combien de fois la ville dépasse la moins peuplée, rapporté à ce dont la plus peuplée la dépasse.
            double bas = Math.Max(1d, moins), place = Math.Log(Math.Max(1d, habitants) / bas) / Math.Log(Math.Max(1d, plus) / bas);
            return 1 + Math.Min(VignettesDeCarte.TAILLE_MAX - 1, (int)(VignettesDeCarte.TAILLE_MAX * Math.Min(1d, Math.Max(0d, place))));
        }

        // Ce que le côté d'une miniature garde quand la vue monte.
        internal static float Recul(float kmParPixel) => Mathf.Lerp(1f, PART_DE_LOIN, Mathf.SmoothStep(0f, 1f, (kmParPixel - RECUL_DE) / (RECUL_A - RECUL_DE)));
        // Le côté d'une miniature, en pixels d'un écran de `CalquesCarte.ECRAN_DE_REFERENCE_PX` pixels de haut.
        public static float CotePx(int forme, bool capitale) => COTES_PX[Mathf.Clamp(forme, 1, VignettesDeCarte.CHATEAU)] * (capitale ? CAPITALE_PLUS_GRANDE : 1f);

        // Pose les villes une fois la carte posée, marque les capitales quand ce qui les dit change, puis règle tout sur la vue.
        public void Pas()
        {
            if (carte == null) return;
            if (racine == null) { if (carte.Lue == null || carte.CellulesPosees == 0) return; Poser(); }
            Capitaliser();
            if (calques == null) calques = GetComponent<CalquesCarte>();
            bool disques = calques != null && calques.Mode == ModeDeCarte.Population;
            if (disques != EnDisques) { EnDisques = disques; foreach (Posee p in posees) Vetir(p); }
            Camera camera = carte.camera; if (camera == null) return; carte.Sol?.Regler(camera);
            // De près, le bourg lui-même est dessiné : la miniature et son nom lui laissent la place.
            Efface = disques || carte.Sol == null ? 0f : carte.Sol.DePres; vignettes.Reste = 1f - Efface; var regard = new Regard(camera, carte.transform); float ecran = regard.Hauteur / CalquesCarte.ECRAN_DE_REFERENCE_PX;
            // Une vue penchée raccourcit le sol : la marge d'un nom se compte à l'écran.
            float penchee = Mathf.Max(0.3f, -Vector3.Dot(camera.transform.forward, carte.transform.up));
            // Des capitales aux autres villes, puis de la plus peuplée à la moins peuplée : une ville se montre si ni elle, ni son écu, ni son nom n'en recouvrent une déjà montrée.
            // De trop loin, une ville qui n'est pas une capitale ne se montre pas ; de plus loin encore, ni celle d'un vassal, hors celle du joueur.
            Montrees = 0; float loin = KmParPixelVise(carte, camera) * ecran; string duJoueur = guerre?.PaysDuJoueur; bool nommees = ForceDesNoms > 0f; reservees.Clear(); libres.Clear();
            foreach (Posee p in posees)
            {
                if (p.Figurine == null) continue; float kmParPixel = regard.KmParPixel(p.Pied), sousElle;
                if (disques)
                {
                    // Un disque a un km de rayon, et se grandit au rayon de ses habitants, jamais sous `MIN_PX_D_UN_DISQUE` pixels de large.
                    p.CotePx = p.CoteKm = 0f; p.Centre = p.Pied; p.RayonKm = sousElle = Mathf.Max(RayonDuDisque(p.Habitants), MIN_PX_D_UN_DISQUE / 2f * kmParPixel);
                }
                else
                {
                    p.CotePx = CotePx(p.Forme, p.Capitale) * ecran * Recul(kmParPixel * ecran); p.CoteKm = Mathf.Max(p.CotePx * kmParPixel, 1e-3f); float haut = VignettesDeCarte.Hauteur(p.Forme);
                    p.RayonKm = Mathf.Max(VignettesDeCarte.DemiLargeur(p.Forme), haut / 2f) * p.CoteKm; p.Centre = p.Pied + new Vector3(0f, 0f, haut / 2f * p.CoteKm); sousElle = vignettes.Pied * p.CoteKm;
                }
                float echelle = disques ? p.RayonKm : p.CoteKm; if (p.Echelle != echelle) { p.Echelle = echelle; p.Figurine.localScale = Vector3.one * echelle; }
                p.Ecran = regard.Place(p.Centre); p.RayonPx = kmParPixel > 0f ? p.RayonKm / kmParPixel : 0f; Cadrer(p, regard, ecran);
                bool libre = Efface < 0.98f && (loin <= KM_PAR_PIXEL_DES_VILLES || p.Capitale && (loin <= KM_PAR_PIXEL_DES_VASSAUX || p.Souveraine || duJoueur != null && p.Pays.Contains(duJoueur)));
                for (int j = 0; j < libres.Count && libre; j++) { Posee q = libres[j]; if (disques ? (p.Ecran - q.Ecran).magnitude < (1f - RECOUVREMENT) * (p.RayonPx + q.RayonPx) : p.Corps.Overlaps(q.Corps) || p.Dessous.Overlaps(q.Corps) || p.Corps.Overlaps(q.Dessous) || p.Dessous.Overlaps(q.Dessous)) libre = false; }
                p.Libre = libre;
                if (libre)
                {
                    // Seul le nom d'une ville qui se montre se pose : lire la hauteur du sol coûte.
                    libres.Add(p); p.PlaceDuNom = carte.SurLeSol(p.Pied.x, p.Pied.z - sousElle - MARGE_DU_NOM_PX * ecran * kmParPixel / penchee, 0f); if (p.Nom != null) p.Nom.localPosition = p.PlaceDuNom;
                    if (p.Capitale && !disques && guerre != null) { var lettres = guerre.LettresImposees; for (int j = 0; j < lettres.Count && libre; j++) if (lettres[j].Overlaps(p.Corps) || lettres[j].Overlaps(p.Dessous)) libre = false; }
                }
                if (libre) Montrees++; p.Montree = libre; if (p.Figurine.gameObject.activeSelf != libre) p.Figurine.gameObject.SetActive(libre); if (libre && p.Capitale && !disques) Armer(p);
                bool nomme = libre && nommees; if (p.Nom != null && p.Nom.gameObject.activeSelf != nomme) p.Nom.gameObject.SetActive(nomme);
                // La plume ne dessine ni montagne ni forêt sous une ville montrée, ni sous son nom.
                if (nomme && !disques) { reservees.Add(new Vector3(p.Centre.x, p.Centre.z, p.CotePx)); if (p.Nom != null) reservees.Add(new Vector3(p.PlaceDuNom.x, p.PlaceDuNom.z, 0.8f * p.CotePx)); }
                // La ville montrée répond au survol et au clic sur tout ce qu'elle couvre, la mer comprise : son ancre tient
                // le lieu de sa cellule où est son pied (d'un siège de l'atlas, celui sous son pied) ; cachée, elle ne couvre rien.
                carte.Ancrer(p, p.Pied, p.CellId >= 0 ? p.CellId : (long?)null, nomme ? p.RayonKm : 0f, p.Centre);
            }
            carte.Sol?.Dessins?.Reserver(reservees); Emprises(regard);
        }

        // La miniature montrée dont le pied est là, en km locaux : ce pied, et ce qu'elle couvre à l'ouest, avec son écu, et à l'est de lui ; nulle s'il n'y en a pas.
        public (Vector3 pied, float ouest, float est)? MiniatureEn(Vector2 place)
        {
            Posee ici = null; float pres = float.PositiveInfinity;
            foreach (Posee p in posees) { if (!p.Montree || p.CoteKm <= 0f) continue; float loin = Vector2.Distance(place, new Vector2(p.Pied.x, p.Pied.z)); if (loin < VignettesDeCarte.DemiLargeur(p.Forme) * p.CoteKm && loin < pres) { ici = p; pres = loin; } }
            if (ici == null) return null; float demi = VignettesDeCarte.DemiLargeur(ici.Forme); return (ici.Pied, (ici.Capitale ? VignettesDeCarte.LargeurDeLEcu(ici.Souveraine) - VignettesDeCarte.DROITE_DE_L_ECU : demi) * ici.CoteKm, demi * ici.CoteKm);
        }
        // Ce que couvre à l'écran la miniature montrée au bourg d'une province (`pied`, en km locaux) ; nulle quand il n'en a pas, ou qu'elle ne se montre pas.
        public Rect? CorpsDe(long cellId, Vector3 pied)
        {
            for (int i = 0; i < posees.Count; i++) { Posee p = posees[i]; if (p.CellId != cellId || !p.Montree || p.CotePx <= 0f || (p.Pied - pied).sqrMagnitude > p.CoteKm * p.CoteKm) continue; float serre = SERRE * p.CotePx; Rect c = p.Corps; return Rect.MinMaxRect(c.xMin - serre, c.yMin, c.xMax + serre, c.yMax); }
            return null;
        }
        // Ce qu'une ville couvre de l'écran : sa miniature et son écu, un peu serrés, puis son nom au-dessous, d'après le nombre de ses lettres.
        void Cadrer(Posee p, in Regard regard, float ecran)
        {
            if (p.CotePx <= 0f) return; Vector2 pied = regard.Place(p.Pied); float demi = VignettesDeCarte.DemiLargeur(p.Forme), serre = SERRE * p.CotePx;
            p.Corps = Rect.MinMaxRect(pied.x + (p.Capitale ? VignettesDeCarte.DROITE_DE_L_ECU - VignettesDeCarte.LargeurDeLEcu(p.Souveraine) : -demi) * p.CotePx + serre, pied.y - vignettes.Pied * p.CotePx, pied.x + demi * p.CotePx - serre, pied.y + VignettesDeCarte.Hauteur(p.Forme) * p.CotePx - serre);
            float corps = CalquesCarte.CORPS_DE_VILLE_PX * ecran, large = p.Nom != null ? LARGEUR_D_UNE_LETTRE * corps * p.Ville.Length : 0f; p.Dessous = new Rect(pied.x - large / 2f, p.Corps.yMin - MARGE_DU_NOM_PX * ecran - corps / 2f, large, corps);
        }
        // La miniature de chaque capitale montrée et son écu, et l'étiquette de son nom comme les calques la mesurent : sa largeur dite par la
        // police au corps posé, sa hauteur de 1,3 corps, et la même marge. Une étiquette pas encore posée n'a que sa miniature.
        void Emprises(in Regard regard)
        {
            emprises.Clear(); places.Clear(); autres.Clear(); if (ForceDesNoms <= 0f) return;
            foreach (Posee p in libres)
            {
                List<Rect> siennes = p.Capitale ? places : autres; int avant = places.Count;
                if (EnDisques) siennes.Add(new Rect(p.Ecran.x - p.RayonPx, p.Ecran.y - p.RayonPx, 2f * p.RayonPx, 2f * p.RayonPx));
                else { Vector2 pied = regard.Place(p.Pied); float demi = VignettesDeCarte.DemiLargeur(p.Forme); siennes.Add(Rect.MinMaxRect(pied.x + (p.Capitale ? VignettesDeCarte.DROITE_DE_L_ECU - VignettesDeCarte.LargeurDeLEcu(p.Souveraine) : -demi) * p.CotePx, pied.y - vignettes.Pied * p.CotePx, pied.x + demi * p.CotePx, pied.y + VignettesDeCarte.Hauteur(p.Forme) * p.CotePx)); }
                if (!p.Capitale) continue;
                Text etiquette = calques != null ? calques.EtiquetteDe(p.Texte) : null;
                if (etiquette != null)
                {
                    if (!largeurs.TryGetValue(etiquette, out var connue) || connue.texte != etiquette.text || connue.points != etiquette.fontSize) largeurs[etiquette] = connue = (etiquette.text, etiquette.fontSize, etiquette.preferredWidth);
                    Vector3 ici = regard.Place(p.PlaceDuNom); float hauteur = 1.3f * etiquette.fontSize;
                    places.Add(new Rect(ici.x - connue.largeur / 2f - 3f, ici.y - hauteur / 2f - 2f, connue.largeur + 6f, hauteur + 4f));
                }
                if (p.Montree) for (int k = avant; k < places.Count; k++) emprises.Add(places[k]);
            }
        }

        // Les km par pixel au point visé : au milieu de l'écran, sur le plan de la carte, mer comprise ; 0 si la caméra ne la regarde pas.
        internal static float KmParPixelVise(CarteDessinee carte, Camera camera)
        {
            Ray rayon = camera.ScreenPointToRay(camera.pixelRect.center); var plan = new Plane(carte.transform.up, carte.transform.position);
            return plan.Raycast(rayon, out float distance) ? FormesDeCarte.KmParPixel(camera, rayon.GetPoint(distance)) : 0f;
        }

        void Poser()
        {
            racine = new GameObject(RACINE).transform; racine.SetParent(transform, false); crees.Add(racine.gameObject); vignettes = vignettes ?? VignettesDeCarte.Peindre();
            long moins = long.MaxValue, plus = long.MinValue;
            foreach (CelluleDeCarte cellule in carte.Lue.Cellules) foreach (VilleDeCarte ville in cellule.Villes) { moins = Math.Min(moins, ville.Population); plus = Math.Max(plus, ville.Population); }
            Transform noms = transform.Find(NOMS); int rang = 0;
            foreach (CelluleDeCarte cellule in carte.Lue.Cellules)
                foreach (VilleDeCarte ville in cellule.Villes)
                {
                    int taille = Taille(ville.Population, moins, plus); Vector3 pied = carte.PositionSurLaCarte(ville.Position, 0f).Value;
                    // Les noms de la carte sont posés dans le même ordre que ses villes.
                    Transform nom = noms != null && rang < noms.childCount && noms.GetChild(rang).name == "Ville " + ville.Nom ? noms.GetChild(rang) : null;
                    var p = new Posee { Nom = nom, Texte = nom != null ? nom.GetComponent<TextMesh>() : null, Pied = pied, Taille = taille, Facon = FaconDe(cellule.CellId), Habitants = ville.Population, CellId = cellule.CellId, Ville = ville.Nom, Rang = rang++ }; Dresser(p); posees.Add(p);
                }
            Trier();
        }
        int FaconDe(long cellId) => VignettesDeCarte.FaconDe(cellId >= 0 ? carte.Paysage?.De(cellId) : null);
        void Dresser(Posee p)
        {
            var objet = new GameObject("Figurine de " + p.Ville, typeof(MeshFilter), typeof(MeshRenderer)); objet.transform.SetParent(racine, false); objet.transform.localPosition = p.Pied; p.Figurine = objet.transform;
            var rendu = objet.GetComponent<MeshRenderer>(); rendu.shadowCastingMode = ShadowCastingMode.Off; rendu.receiveShadows = false; Vetir(p);
        }
        // Ce que la ville montre : sa miniature, avec l'écu d'une capitale ; ou son disque, sur la carte de la population.
        void Vetir(Posee p)
        {
            if (p.Figurine == null) return; p.Figurine.GetComponent<MeshFilter>().sharedMesh = EnDisques ? Disque() : vignettes.Ville(p.Facon, p.Forme, p.Rang); p.Figurine.GetComponent<MeshRenderer>().sharedMaterial = EnDisques ? Matiere() : vignettes.DesVilles;
            bool armee = p.Capitale && !EnDisques;
            if (armee && p.Ecu == null)
            {
                var objet = new GameObject(ECU, typeof(MeshFilter), typeof(MeshRenderer)); objet.transform.SetParent(p.Figurine, false);
                p.Ecu = objet.GetComponent<MeshRenderer>(); p.Ecu.sharedMaterial = vignettes.DesEcus; p.Ecu.shadowCastingMode = ShadowCastingMode.Off; p.Ecu.receiveShadows = false; p.Armes = null;
            }
            if (p.Ecu == null) return; if (p.Ecu.gameObject.activeSelf != armee) p.Ecu.gameObject.SetActive(armee); if (armee) p.Ecu.GetComponent<MeshFilter>().sharedMesh = vignettes.Ecu(Blasons.PROPORTION, p.Souveraine);
        }
        // L'écu du pays dont elle est la capitale, à la couleur du moment.
        void Armer(Posee p)
        {
            if (p.Ecu == null) return; ArmesLues lues = armes?.Invoke(); string pays = p.Pays[0]; Color couleur = guerre.CouleurDuPays(pays); if (p.Armes != null && p.ArmeDe == (lues, pays, couleur)) return;
            p.ArmeDe = (lues, pays, couleur); Texture siennes = Blasons.De(lues, pays, couleur); if (p.Armes == siennes) return; p.Armes = siennes; bloc = bloc ?? new MaterialPropertyBlock(); bloc.SetTexture(VignettesDeCarte.IMAGE, siennes); p.Ecu.SetPropertyBlock(bloc);
        }
        // Les capitales d'abord, celles des souverains en tête ; puis les plus peuplées ; à habitants égaux, dans l'ordre où la carte les sert.
        void Trier() => posees.Sort((a, b) => a.Capitale != b.Capitale ? b.Capitale.CompareTo(a.Capitale) : a.Souveraine != b.Souveraine ? b.Souveraine.CompareTo(a.Souveraine) : a.Habitants != b.Habitants ? b.Habitants.CompareTo(a.Habitants) : a.DeLAtlas != b.DeLAtlas ? a.DeLAtlas.CompareTo(b.DeLAtlas) : a.Rang.CompareTo(b.Rang));

        // Le siège de chaque pays tenant, lu dans ce que le monde sert ; refait seulement quand le résultat change.
        void Capitaliser()
        {
            TerresDeLaCarte terres = guerre?.Terres; if (terres == null) return;
            JouablesLus lus = jouables?.Invoke(); AtlasLu lu = atlas?.Atlas; string absence = atlas?.Absence;
            // Tant que les jouables ou l'atlas sont en lecture, rien ne se décide : un siège n'est introuvable qu'une fois tout lu.
            if (lus == null || (atlas != null && lu == null && absence == null)) return;
            if (lues.terres == terres && lues.jouables == lus && lues.atlas == lu && lues.absence == absence) return; lues = (terres, lus, lu, absence); Capitaliser(terres, lus, lu);
        }
        // À part : une fonction dont les lambdas retiennent des variables alloue dès qu'on y entre, et celle du dessus passe à chaque image.
        void Capitaliser(TerresDeLaCarte terres, JouablesLus lus, AtlasLu lu)
        {
            var fiches = new Dictionary<string, FicheJouable>(); if (lus != null) foreach (var f in lus.Fiches) fiches[f.Id] = f;
            var sieges = new Dictionary<string, SiegeDeLAtlas>(); if (lu != null) foreach (var s in lu.Sieges) sieges[s.Maison] = s;
            var enVille = new Dictionary<string, VilleDUnSiege>(); if (lu != null) foreach (var s in lu.SiegesEnVille) enVille[s.Maison] = s;
            var villes = new Dictionary<(long, string), Posee>(); var parNom = new Dictionary<string, Posee>(); var doubles = new HashSet<string>();
            foreach (Posee p in posees) if (!p.DeLAtlas) { villes[(p.CellId, p.Ville)] = p; if (!parNom.ContainsKey(p.Ville)) parNom[p.Ville] = p; else doubles.Add(p.Ville); }
            var tenants = new HashSet<string>(terres.Terres.Select(t => t.Pays).Where(p => p != null));
            var choix = new List<(string pays, Posee ville, SiegeDeLAtlas siege)>(); var absents = new List<(string, string, string)>();
            foreach (PaysDeLaCarte pays in terres.Pays.Where(p => tenants.Contains(p.Id)).OrderBy(p => p.Id, StringComparer.Ordinal))
            {
                string maison = pays.Maison?.Id, nom = pays.Nom ?? pays.Id;
                fiches.TryGetValue(maison ?? "", out FicheJouable fiche); SiegeJouable siege = fiche?.Siege;
                // La ville de ce nom dans la cellule du siège ; sinon la seule ville de ce nom sur la carte (le siège servi peut tenir à une cellule voisine de la ville).
                Posee ville = null;
                if (siege?.CellId is long cellule && siege.Nom != null && !villes.TryGetValue((cellule, siege.Nom), out ville) && !doubles.Contains(siege.Nom)) parNom.TryGetValue(siege.Nom, out ville);
                // Une maison qu'on ne joue pas, une république ou l'Église, n'a pas de fiche : l'atlas dit la ville où elle siège.
                if (ville == null && fiche == null && maison != null && enVille.TryGetValue(maison, out VilleDUnSiege sienne)) villes.TryGetValue((sienne.CellId, sienne.Ville), out ville);
                if (ville != null) choix.Add((pays.Id, ville, null));
                else if (maison != null && sieges.TryGetValue(maison, out SiegeDeLAtlas auSiege)) choix.Add((pays.Id, null, auSiege));
                else absents.Add((pays.Id, nom, maison == null ? "maison non servie" : fiche == null ? "maison sans siège servi"
                    : siege.CellId == null ? "siège hors de la carte" : lu == null ? "atlas non lu" : "siège « " + siege.Nom + " » ni ville de la carte ni siège de l'atlas"));
            }
            var sb = new StringBuilder(); foreach (var (p, v, s) in choix) sb.Append(p).Append('>').Append(v != null ? v.CellId + "/" + v.Ville : "atlas/" + s.Maison).Append(';');
            foreach (var a in absents) sb.Append('!').Append(a.Item1).Append(a.Item3);
            if (sb.ToString() == signature) return;
            signature = sb.ToString(); introuvables.Clear(); introuvables.AddRange(absents);
            // Les sièges de l'atlas d'avant partent ; les villes perdent leur marque.
            foreach (Posee p in posees.Where(p => p.DeLAtlas).ToList()) { posees.Remove(p); carte.Desancrer(p); Detruire(p.Figurine.gameObject); if (p.Nom != null) Detruire(p.Nom.gameObject); }
            foreach (Posee p in posees) { p.Pays.Clear(); p.Souveraine = false; }
            if (racineDesCapitales == null) { racineDesCapitales = new GameObject(CAPITALES).transform; racineDesCapitales.SetParent(transform, false); crees.Add(racineDesCapitales.gameObject); }
            var deLAtlas = new Dictionary<string, Posee>(); int rang = posees.Count;
            foreach (var (p, v, s) in choix)
            {
                Posee ou = v;
                if (ou == null && !deLAtlas.TryGetValue(s.Maison, out ou))
                {
                    Vector3 pied = carte.PositionSurLaCarte(s.Point, 0f).Value;
                    var texte = new GameObject("Ville " + s.Nom).AddComponent<TextMesh>(); texte.transform.SetParent(racineDesCapitales, false); texte.text = s.Nom; texte.anchor = TextAnchor.MiddleCenter;
                    texte.transform.SetLocalPositionAndRotation(carte.SurLeSol(pied.x, pied.z, CarteDessinee.HAUTEUR_NOM), Quaternion.Euler(90, 0, 0));
                    // La terre où il est posé : le relief en dit la cellule ; un siège au large n'en a pas.
                    long cellule = carte.LieuSous(carte.transform.TransformPoint(pied))?.cellule.CellId ?? -1;
                    ou = new Posee { Nom = texte.transform, Texte = texte, Pied = pied, Taille = TAILLE_D_UN_SIEGE, Facon = FaconDe(cellule), Habitants = 0, CellId = -1, Ville = s.Nom, Rang = rang++, DeLAtlas = true }; Dresser(ou);
                    posees.Add(ou); deLAtlas[s.Maison] = ou;
                }
                // Une ville capitale de plusieurs pays porte l'écu du premier d'entre eux qui n'a pas de suzerain.
                bool souverain = terres.SuzerainDe(p) == null; if (souverain && !ou.Souveraine) ou.Pays.Insert(0, p); else ou.Pays.Add(p); ou.Souveraine |= souverain;
            }
            foreach (Posee p in posees) { p.Armes = null; Vetir(p); }
            nomsDesCapitales.Clear(); foreach (Posee p in posees) if (p.Capitale && p.Texte != null) nomsDesCapitales.Add(p.Texte);
            Trier(); VersionDesTextes++;
        }

        // Le disque d'une ville sur la carte de la population : d'encre, bordé de papier, le même pour toutes.
        Mesh Disque() { if (disque == null) { disque = FormesDeCarte.Disque(SocleInterface.Couleur("encre"), SocleInterface.Couleur("papier")); crees.Add(disque); } return disque; }
        Material Matiere() { if (matiere == null) { matiere = FormesDeCarte.Matiere(SocleInterface.Couleur("cuivre")); matiere.name = RACINE; crees.Add(matiere); } return matiere; }
        static void Detruire(UnityEngine.Object o) { if (o == null) return; if (Application.isPlaying) Destroy(o); else DestroyImmediate(o); }
    }
}
