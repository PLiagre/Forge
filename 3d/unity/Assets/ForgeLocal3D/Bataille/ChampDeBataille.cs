using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // La racine d'une bataille en 3D : elle ouvre celle que la carte lui remet, dresse le champ que le monde sert et ses hommes, joue le film des pas que le monde calcule, et lui porte les ordres du
    // joueur. Elle n'en décide rien. Son écran est `PosteDeLaBataille`.
    [RequireComponent(typeof(VilleDeMontagne)), DefaultExecutionOrder(-10)] // le film avance avant la main, la caméra et l'écran
    public sealed class ChampDeBataille : MonoBehaviour
    {
        public const string SCENE = PassageALaBataille.SCENE; static readonly TimeSpan DELAI = TimeSpan.FromSeconds(20);
        public ReglagesDeBataille reglages;

        public BatailleLue Bataille { get; private set; }
        public VilleDeMontagne Ville { get; private set; } public DecorDeBataille Terrain { get; private set; } public ArmeesDeBataille Armees { get; private set; }
        public Livree[] Livrees { get; set; }                       // les couleurs des camps ; nul : celles de deux inconnus
        public bool Pret { get; private set; }

        // Ce qui n'existe que pour une bataille menée avec le monde.
        public DossierDeBataille Dossier { get; private set; } public Meneur Meneur { get; private set; } public MainDeBataille Main { get; private set; } public CameraDeBataille Oeil { get; private set; }
        public int Port { get; set; } = PanneauLieu.DEFAULT_SERVICE_PORT; public int Camp { get; private set; } = -1;   // celui du joueur ; −1, il regarde
        public string Absence { get; private set; }                 // pourquoi le champ ne s'ouvre pas ; nul tant qu'il s'ouvre
        public bool Menee { get; private set; }                     // le joueur donne les ordres ; sinon, son capitaine
        public bool Confiante => confies > 0;                       // le monde n'a pas encore dit qui mène
        public event Action<string> Refuse = _ => { };              // un ordre que le monde n'a pas pris, et pourquoi

        sealed class Attente { public OrdreDeTroupe ordre; public int depuis; }
        readonly Dictionary<int, Attente> attentes = new Dictionary<int, Attente>(); readonly Dictionary<int, OrdreDeTroupe> suivis = new Dictionary<int, OrdreDeTroupe>(); LiaisonDuChamp liaison; ClientBataille client; BatailleLue lue; int confies; bool parti;

        void Awake() { Ville = GetComponent<VilleDeMontagne>(); Ville.Preparer(); }

        void Start()
        {
            if (Bataille != null) return; gameObject.AddComponent<PosteDeLaBataille>(); if (Array.IndexOf(Environment.GetCommandLineArgs(), MesureDeMontagne.ARGUMENT) >= 0) gameObject.AddComponent<BancDeBataille>();
            if (PassageALaBataille.Prendre() is (long bataille, int port)) Ouvrir(port, () => DossierDeBataille.Lire(port, bataille)); else if (EssaiDeBataille.AuLancement is EssaiDeBataille essai) Ouvrir(essai.Port, essai.Monter); else Absence = "aucune bataille ne vous attend";
        }

        // Lit le dossier hors du fil principal, puis dresse le champ et remet la main au joueur.
        public void Ouvrir(int port, Func<DossierDeBataille> lire) { Port = port; Absence = null; StopAllCoroutines(); StartCoroutine(Entrer(lire)); }
        IEnumerator Entrer(Func<DossierDeBataille> lire)
        {
            var vol = Task.Run(lire); while (!vol.IsCompleted) yield return null; var d = vol.IsFaulted ? DossierDeBataille.Manque(vol.Exception.GetBaseException().Message) : vol.Result; if (d.Absence != null) { Absence = d.Absence; yield break; }
            Dossier = d; Camp = d.Maison == null ? -1 : d.Bataille.CampDe(d.Maison)?.Numero ?? -1; Livrees = d.Livrees(Camp);
            // Une bataille en cours se prend où elle en est ; une bataille finie se revoit depuis le début.
            yield return Dresser(d.Bataille, d.Bataille.Etat == BatailleLue.EN_COURS ? double.MaxValue : 0); if (Pret) Mener();
        }

        // Dresse le champ de cette bataille, puis ses armées, sans rien demander au monde.
        public void Montrer(BatailleLue bataille) { if (bataille == null) throw new ArgumentNullException(nameof(bataille)); StopAllCoroutines(); StartCoroutine(Dresser(bataille, 0)); }
        IEnumerator Dresser(BatailleLue bataille, double temps)
        {
            Pret = false; Bataille = bataille; if (Terrain == null) Terrain = bataille.Champ.Place != null ? Enfant<CiteAssaillie>("Ville") : (DecorDeBataille)Enfant<TerrainDeBataille>("Champ"); if (Livrees != null) Terrain.Assaillant = Livrees[0].robe; yield return Terrain.Batir(Ville, bataille, Port); if (Terrain.Absence != null) { Absence = Terrain.Absence; yield break; } if (Armees == null) Armees = Enfant<ArmeesDeBataille>("Armées"); Armees.Lever(reglages, bataille, Terrain, Livrees, temps); Pret = true;
        }
        T Enfant<T>(string nom) where T : Component { var go = new GameObject(nom); go.transform.SetParent(transform, false); return go.AddComponent<T>(); }

        void Mener()
        {
            long id = Bataille.Identifiant; client = new ClientBataille(Port, DELAI); Meneur = new Meneur(Bataille, Armees.Film, pas => client.Avancer(id, pas), duree => Armees.Avancer((float)duree)); if (Camp >= 0 && Bataille.Etat == BatailleLue.EN_COURS) liaison = LiaisonDuChamp.Locale(Port, Dossier.Maison, id);
            if (!Ville.vue.TryGetComponent<CameraDeBataille>(out var oeil)) oeil = Ville.vue.gameObject.AddComponent<CameraDeBataille>(); Oeil = oeil; Oeil.sol = Terrain.Hauteur; Oeil.faite = Bataille.Champ.Place != null ? Terrain.Faite : (Func<float, float, float>)null; Oeil.portee = new float2(Bataille.Champ.Largeur, Bataille.Champ.Profondeur) / 2; var marques = Enfant<Marques>("Marques"); marques.Preparer(reglages.shaderMarques);
            Main = gameObject.AddComponent<MainDeBataille>(); Main.Prendre(Armees, Oeil, marques, Camp); Main.Mene = () => Menee; Main.EnCours = OrdreDe; Main.Donner = Donner; Main.Dire = dit => Refuse(dit); Recevoir(); SePlacer(true);
        }

        // Derrière les siens, face à l'ennemi ; de qui ne fait que regarder, le côté d'où le champ se voit tout entier.
        public void SePlacer(bool tout_de_suite = false)
        {
            float2 siens = 0, autres = 0; float n = 0, m = 0; for (int i = 0; i < Bataille.Troupes.Length; i++) { if (!Main.Presente(i)) continue; var v = Armees.Scene.Vues[i]; if (Bataille.Troupes[i].Camp == math.max(0, Camp)) { siens += v.centre * v.hommes; n += v.hommes; } else { autres += v.centre * v.hommes; m += v.hommes; } }
            siens /= math.max(1, n); autres = m > 0 ? autres / m : siens + new float2(0, 100); float2 vers = math.normalizesafe(autres - siens, new float2(0, 1)); float2 vise = siens + vers * 45; Oeil.Aller(new Vector2(vise.x, vise.y), math.degrees(math.atan2(vers.x, vers.y)), Camp >= 0 ? 125 : 210, tout_de_suite, 0);
        }

        // ---------- À chaque image ----------

        void Update()
        {
            if (Meneur == null) return; if (liaison != null) foreach (var r in liaison.Ramasser()) Repondre(r); Meneur.Pas(Time.unscaledDeltaTime, Time.realtimeSinceStartupAsDouble); if (!ReferenceEquals(lue, Meneur.Lue)) Recevoir();
        }

        // Le monde a rendu la suite : qui mène, et l'ordre que suit chaque troupe.
        void Recevoir()
        {
            lue = Meneur.Lue; if (confies == 0) Menee = Camp >= 0 && lue.Camps[Camp].DuJoueur; suivis.Clear();
            for (int k = lue.Ordres.Count - 1; k >= 0; k--)
            {
                var o = lue.Ordres[k]; if (o.DuJoueur && attentes.TryGetValue(o.Troupe, out var a) && k >= a.depuis) attentes.Remove(o.Troupe); if (!suivis.ContainsKey(o.Troupe)) suivis[o.Troupe] = new OrdreDeTroupe { Troupe = o.Troupe, Ordre = o.Ordre, Vers = o.Vers, Face = o.Face, Front = o.Front, Cible = o.Cible == EtatDeTroupe.RIEN ? (int?)null : o.Cible };
            }
        }

        // L'ordre qu'une troupe suit : le dernier donné, que le monde l'ait déjà inscrit ou non.
        OrdreDeTroupe OrdreDe(int troupe) => attentes.TryGetValue(troupe, out var a) ? a.ordre : suivis.TryGetValue(troupe, out var o) ? o : null;

        void Donner(List<OrdreDeTroupe> ordres, string quoi)
        {
            if (liaison == null || ordres.Count == 0) return; foreach (var o in ordres) attentes[o.Troupe] = new Attente { ordre = o, depuis = lue.Ordres.Count }; liaison.Ordonner(ordres, quoi);
        }

        // Le joueur remet la bataille à son capitaine, ou la reprend.
        public void Confier() { if (liaison == null || Meneur.Lue.Etat != BatailleLue.EN_COURS || confies > 0) return; confies++; liaison.Confier(Menee, Menee ? CONFIEE : REPRISE); }
        const string CONFIEE = "confiée", REPRISE = "reprise";

        void Repondre(ReponseDuMonde r)
        {
            if (r.Quoi == CONFIEE || r.Quoi == REPRISE) { confies--; if (r.Refus != null) { Refuse(r.Refus); return; } Menee = r.Quoi == REPRISE; attentes.Clear(); suivis.Clear(); Main.Lacher(); return; }
            // Ce que le monde n'a pas pris ne se montre plus.
            foreach (int t in attentes.Where(a => !r.Ordres.Contains(a.Value.ordre) && r.Demandes != null && r.Demandes.Contains(a.Value.ordre)).Select(a => a.Key).ToList()) attentes.Remove(t); if (r.Refus != null) Refuse(r.Refus);
        }

        // Rend l'écran à la carte ; une bataille inachevée y attend le joueur.
        public void Revenir() { if (parti) return; Meneur?.Arreter(); long cellule = Bataille?.CellId ?? 0, id = Bataille?.Identifiant ?? 0; parti = PassageALaBataille.Revenir(id, cellule, Port); }

        void OnDestroy() { liaison?.Dispose(); client?.Dispose(); }
    }
}
