using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;

namespace ForgeLocal3D
{
    // Les outils se prennent par la barre de la ville (BarreDeLaVille, composée par OutilsDeLaVille à chaque image) : Rue,
    // Parcelle, Caserne, puis Valider et Annuler, et « Retour à la carte » ; R, P, 4, Entrée, Échap et C en sont les raccourcis,
    // lus d'après la table des gestes. Sans outil en main, un clic sur le terrain ne pose rien ; un clic sur un bouton n'atteint
    // jamais le terrain. Outil Rue : clic gauche pose un point, Valider trace la route, Annuler rend la main sans outil.
    // Le clic ne fait que convertir un point d'écran en point du terrain.
    // L'outil ne pose pas la route : il l'essaie sur le relief (DesertRoads.Poser
    // en essai, qui refuse la route trop raide), la dépose au monde comme intention `tracer_route`,
    // puis dessine au tick suivant les rues neuves que `/plan` publie. Toute route en chantier est
    // en terre battue. Le panneau de mise au point (Message, TexteDesOutils) reste pour les épreuves : les deux TextMesh de
    // la caméra le gardent sans le dessiner, et le cabinet de la ville ne l'écrit plus ; le joueur lit la ligne de la barre.
    // Au lancement, l'outil lit le plan de sa cellule et pose toutes ses rues, dans l'ordre
    // du plan, sur une copie vierge du terrain. Une rue que le relief refuse reste au plan : le panneau
    // la déclare par son identifiant. Unity ne garde aucun plan à lui : relancé, il redessine la même ville.
    // Après les rues, l'outil trace au sol chaque parcelle du plan (DesertParcelles) : cordeau
    // en chantier, bornes achevée. Il les redessine toutes à l'ouverture, après une route et par Rafraichir.
    // Après les parcelles, la pièce du kit à l'étape de chaque bâtiment du plan (DesertBatiments).
    // P passe en mode parcelle. Deux coins posés le long d'une rue, Entrée calcule la parcelle
    // (TraceDeParcelle) et dépose `decouper_parcelle` au monde ; Attendre la dessine au tick suivant. Un refus
    // de l'outil n'atteint jamais le monde ; celui du monde s'affiche avec sa raison. Échap rend la main sans outil.
    // 1, 2, 3 passent en mode bâtiment (maison, scierie, four). Un clic sur une parcelle forme la pose
    // (PoseDeBatiment) et dépose `poser_batiment` au monde ; Attendre dessine la pièce au tick suivant.
    // Ouvrir(cellule) ouvre la ville d'une autre cellule, celle des lectures et des dépôts suivants, sur le
    // même service local ; rien de l'ancienne cellule (points, mode, reçu, dépôt en attente, relevés de pose) ne la suit.
    // Au lancement, Lancer applique la décision : la cellule du siège du joueur, la carte de 1400, ou l'absence.
    // C revient à la carte, Espace suspend ou reprend. Le clavier reste ici ; le pont n'en a pas.
    // Après les maisons, l'enceinte du plan (DesertEnceinte), tours, pans et porte à l'étape du chantier.
    // E passe en mode enceinte. Chaque clic pose un coin, un trait rouge fermé suit le tracé ; Entrée dépose
    // `tracer_enceinte` au monde, seul juge, et Attendre dessine le mur au tick suivant. L'outil ne refuse que moins de trois coins.
    // 4 passe en mode caserne : le bouton dit son prix, lu dans le devis de la levée (`/guerres/ordres`, DevisDeLaCaserne), et un clic sur une
    // parcelle forme `batir_dans_une_province` (PoseDeCaserne) pour la maison du joueur. Le monde juge ; la caserne se dessine
    // sur sa parcelle avec les bâtiments du plan. Hors d'un dépôt, l'outil relit le plan chaque seconde et redessine la ville
    // quand une étape y change : la caserne monte des piquets aux murs puis s'achève sous les yeux du joueur.
    public sealed class DesertRoadTool : MonoBehaviour
    {
        public DesertRoads roads;public Camera view;
        public const string Revetement="terre";public double largeur=4;
        // Piloté par le contrôle : ni souris ni clavier, et Attendre appelé par lui.
        public bool automatique;
        public Mesh maillageCivil;public Material materiauCivil;PassantsDeLaVille passants; // VAT, les deux scènes de ville.
        readonly List<(double x,double y)> points=new();
        public (double x,double y)[] Derniers{get;private set;}=new (double,double)[0];
        public string Message{get;private set;}="";
        // Le texte d'aide du panneau tel que Afficher l'a composé : message, état du mode, relief, gestes.
        public string TexteDesOutils{get;private set;}="";
        // Le service du monde : la cellule lue sur la ligne de commande, le port du service local.
        public long Cellule{get;private set;}=-1;public int Port{get;private set;}=-1;
        // Le reçu du dernier dépôt ; null tant que rien n'est déposé.
        public RecuIntention Recu{get;private set;}
        // Les rues neuves du plan dessinées par Attendre : identifiant et résultat de la pose.
        public readonly List<(long identifiant,DesertRoads.Resultat resultat)> Posees=new();
        // Chaque rue essayée à l'ouverture, dans l'ordre du plan, acceptée ou refusée ;
        // le tick du plan lu à l'ouverture, -1 tant qu'aucun ne l'a été.
        public readonly List<(long identifiant,DesertRoads.Resultat resultat)> Ouverture=new();
        public long TickOuverture{get;private set;}=-1;
        // Le dernier dessin des parcelles, dans l'ordre du plan (cordeau, bornes ou refusee).
        public readonly List<(long identifiant,string etat,string message)> Parcelles=new();
        public Transform RacineParcelles=>parcelles?.Racine;
        public string EmpreinteParcelles=>parcelles?.Empreinte??"";
        DesertParcelles parcelles;string erreurParcelles;
        // Le dernier dessin des bâtiments, dans l'ordre du plan (piquets, murs, fini ou refusee).
        public readonly List<(long identifiant,string etat,string message)> Batiments=new();
        public Transform RacineBatiments=>batiments?.Racine;
        public string EmpreinteBatiments=>batiments?.Empreinte??"";
        DesertBatiments batiments;string erreurBatiments;
        DesertEnceinte enceinte;string erreurEnceinte;
        public DesertEnceinte Enceinte=>enceinte;
        // Les maisons de la base, jamais mêlées aux bâtiments de geste.
        DesertMaisons1400 maisons;
        public DesertMaisons1400 Maisons=>maisons;
        // Les rues de la base en rubans posés sur le sable, redessinés avec les maisons, juste avant elles.
        DesertRues1400 rues1400;public DesertRues1400 Rues1400=>rues1400;
        public int PiecesAvantMaisons{get;private set;}=-1;
        public string EmpreinteAvantMaisons{get;private set;}="";
        ClientIntention depot;ClientPlan plan;string erreurCellule;
        LectureCarte carte;bool carteLue;string reliefOuvert;
        // Les rues déjà essayées dans la session, posées ou refusées : aucune n'est posée deux fois, ni réessayée.
        readonly HashSet<long> essayees=new();
        RecuIntention enAttente;double prochaineLecture;
        TextMesh panneau,halo;
        // Le mode parcelle, et le dernier calcul de l'outil (null tant qu'aucun n'a été fait).
        public bool ModeParcelle{get;private set;}
        public ParcelleTracee Tracee{get;private set;}
        // La nature choisie (null hors du mode bâtiment), et le dernier calcul de pose (null tant qu'aucun n'a été fait).
        public string NatureBatiment{get;private set;}
        public bool ModeBatiment=>NatureBatiment!=null;
        public BatimentPose Pose{get;private set;}
        // Le mode enceinte. Le tracé en cours (null sans matériau de base) montre les points posés dans tous les modes :
        // la rue, le contour de l'enceinte, et la parcelle telle que l'outil la calcule (ses deux coins tant qu'il la refuse).
        public bool ModeEnceinte{get;private set;}public LineRenderer Trace{get;private set;}
        IReadOnlyList<PointLocal> contourParcelle=new PointLocal[0];
        // Le mode caserne, le dernier calcul de sa pose (null tant qu'aucun n'a été fait) et son devis lu au monde
        // (null tant qu'il n'est pas lu ; `AbsenceDuDevis` en nomme alors la cause).
        public bool ModeCaserne{get;private set;}
        public CasernePosee PoseCaserne{get;private set;}
        public LeveeLue DevisDeLaLevee{get;private set;}public string AbsenceDuDevis{get;private set;}
        // Le dernier dessin des bâtiments de province du plan (piquets, murs, fini, refusee ou sans_parcelle).
        public readonly List<(long identifiant,string etat,string message)> BatimentsDeProvince=new();
        CommandesDeVille commandes;
        // L'outil Rue en main. Sans lui ni aucun autre mode, aucun outil n'est en main : un clic sur le terrain ne pose rien.
        public bool ModeRue{get;private set;}
        public OutilDeLaVille Outil=>ModeParcelle?OutilDeLaVille.Parcelle:ModeBatiment?OutilDeLaVille.Batiment:ModeEnceinte?OutilDeLaVille.Enceinte
            :ModeCaserne?OutilDeLaVille.Caserne:ModeRue?OutilDeLaVille.Rue:OutilDeLaVille.Aucun;
        // La barre des outils et la composition qu'elle montre, refaite à chaque image ; ce que le dernier geste a rendu.
        public BarreDeLaVille Barre{get;private set;}public CompositionDesOutils Composition{get;private set;}
        IssueDuGeste issue;string texteIssue;Dictionary<GesteDeLaVille,Action> gestes;
        // Le devis de la caserne relu au monde pour son bouton ; la caserne déposée en attente du tick, et celle du dernier plan dessiné.
        DevisDeLaCaserne devisCaserne;bool caserneDeposee,retourLance;CaserneDeLaVille caserneDuPlan;
        // Les touches de la table des gestes, par position physique : sur un clavier AZERTY, « ' 4 » sans Maj.
        static readonly Dictionary<string,Key[]> Touches=new(){{"R",new[]{Key.R}},{"P",new[]{Key.P}},{"4",new[]{Key.Digit4,Key.Numpad4}},
            {"Entrée",new[]{Key.Enter,Key.NumpadEnter}},{"Échap",new[]{Key.Escape}},{"C",new[]{Key.C}}};
        const string Aide="Clic : poser un point · Entrée : tracer la route · Échap : annuler · P : parcelle · 1, 2, 3 : bâtiment · 4 : caserne · E : enceinte";
        const string AideEnceinte="Clic : poser un coin du mur · Entrée : déposer l'enceinte · Échap : annuler";
        const string SansTrace="Pas de matériau de base : le tracé ne se voit pas.";
        const string AideParcelle="Clic : un coin sur la rue, puis le coin opposé au fond de la parcelle · Entrée : déposer la parcelle · Échap : annuler";
        const string AideBatiment="Clic : poser sur une parcelle · 1 : maison · 2 : scierie · 3 : four · 4 : caserne · Échap : annuler";
        const string AideCaserne="Clic : poser la caserne sur une parcelle achevée · Échap : annuler";
        const string Gestes="C : carte · Espace : pause / reprendre";
        const double PeriodeLecture=.25,PeriodeSuivi=1;
        // L'état du plan que montre le dernier dessin : ses rues, ses parcelles achevées ou non, l'étape de chaque bâtiment
        // et de l'enceinte. Le suivi ne redessine que s'il change.
        string etatDessine;double prochainSuivi;
        static readonly TimeSpan Delai=TimeSpan.FromSeconds(1);
        // L'aiguillage du lancement lit /monde puis /maison ; les gestes gardent leur délai.
        static readonly TimeSpan DelaiAiguillage=TimeSpan.FromSeconds(5);
        const string CarteOuverte="La carte de 1400 s'ouvre : aucune capitale à ouvrir ici.";

        void Awake()
        {
            var font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            TextMesh Texte(string nom,Transform parent,Color couleur)
            {
                var go=new GameObject(nom);go.transform.SetParent(parent,false);
                var t=go.AddComponent<TextMesh>();t.font=font;go.GetComponent<MeshRenderer>().sharedMaterial=font.material;
                t.fontSize=64;t.anchor=TextAnchor.LowerLeft;t.color=couleur;return t;
            }
            panneau=Texte("Panneau des routes",view.transform,new Color(.12f,.06f,.03f));
            halo=Texte("Halo",panneau.transform,new Color(1f,.95f,.84f,.9f));
            // Les TextMesh portent le texte, ils ne le dessinent plus : le cabinet de la ville l'écrit sur l'image.
            panneau.GetComponent<MeshRenderer>().enabled=false;halo.GetComponent<MeshRenderer>().enabled=false;
            // Le cabinet n'écrit plus le texte des outils : la barre le remplace.
            var cabinet=gameObject.AddComponent<Forge.Interface.CabinetDeVille>();cabinet.Initialiser(view,FindFirstObjectByType<PanneauLieu>(),null);
            var defaut=Forge.Pont.MateriauDeBase.Prendre();
            if(defaut){var go=new GameObject("Tracé en cours");go.transform.SetParent(transform,false);Trace=go.AddComponent<LineRenderer>();Trace.loop=true;
                Trace.widthMultiplier=1.5f;Trace.material=new Material(defaut){name="Tracé en cours",color=new Color(.6f,.05f,.05f)};Trace.positionCount=0;Trace.enabled=false;}
            Port=PanneauLieu.DEFAULT_SERVICE_PORT;commandes=new CommandesDeVille(Port);
            PoserLaBarre(cabinet.Toile);
            // Une ville ouverte depuis la carte prend la cellule que le passage a remise à sa scène.
            Lancer(Environment.GetCommandLineArgs(),Application.isEditor,FindFirstObjectByType<PanneauLieu>(),PassageALaCapitale.PrendreCelluleRemise(gameObject.scene.name));
            // Sans matériau, aucune parcelle n'est jamais dessinée : le panneau le dit.
            try{parcelles=new DesertParcelles(transform,roads.terrain);}
            catch(InvalidOperationException e){erreurParcelles=e.Message;}
            // Sans kit, aucun bâtiment n'est jamais dessiné : le panneau le dit.
            try{batiments=new DesertBatiments(transform,roads.terrain);}
            catch(InvalidOperationException e){erreurBatiments=e.Message;}
            try{enceinte=new DesertEnceinte(transform,roads.terrain,KitDesBatiments.Charger());}
            catch(InvalidOperationException e){erreurEnceinte=e.Message;}
            rues1400=new DesertRues1400(transform,roads.terrain,roads.terreBattue);maisons=new DesertMaisons1400(transform,roads.terrain);
            passants=gameObject.AddComponent<PassantsDeLaVille>();passants.Brancher(maillageCivil,materiauCivil,roads.terrain,this);
            Afficher(erreurCellule??erreurParcelles??erreurBatiments??Aide);
        }
        void Start()=>Ouvrir();

        // La barre sous la toile du cabinet, habillée par le socle de l'interface. La toile reçoit les clics, et la scène un
        // système d'événements si elle n'en a pas. Chaque raccourci de la table a sa touche : sinon la ville ne s'ouvre pas.
        void PoserLaBarre(Canvas toile)
        {
            foreach(var (_,nom,touche) in OutilsDeLaVille.Gestes)if(!Touches.ContainsKey(touche))throw new InvalidOperationException("raccourci « "+touche+" » de « "+nom+" » sans touche lue");
            if(!toile.GetComponent<UnityEngine.UI.GraphicRaycaster>())toile.gameObject.AddComponent<UnityEngine.UI.GraphicRaycaster>();
            if(!FindFirstObjectByType<UnityEngine.EventSystems.EventSystem>())
                new GameObject("Événements de la ville",typeof(UnityEngine.EventSystems.EventSystem),typeof(UnityEngine.InputSystem.UI.InputSystemUIInputModule));
            var fabrique=new FabriqueDeLaBarre((parent,nom,action)=>Forge.Interface.SocleInterface.Commande(parent,nom,0,0,action),
                parent=>Forge.Interface.SocleInterface.Texte(parent,"",0,0,100),(parent,titre,l,h)=>Forge.Interface.SocleInterface.Panneau(parent,titre,0,0,l,h),
                // Le libellé d'une commande est clair sur le bois ; grisée, la commande pâlit et son libellé passe à l'encre.
                actif=>Forge.Interface.SocleInterface.Couleur(actif?"papier":"encre"));
            gestes=new Dictionary<GesteDeLaVille,Action>{{GesteDeLaVille.Rue,EntrerRue},{GesteDeLaVille.Parcelle,EntrerParcelle},{GesteDeLaVille.Caserne,EntrerCaserne},
                {GesteDeLaVille.Valider,ValiderEnMain},{GesteDeLaVille.Annuler,Annuler},{GesteDeLaVille.Retour,Retourner}};
            Barre=new BarreDeLaVille(toile.transform,fabrique,gestes);
            devisCaserne=new DevisDeLaCaserne(Port);
            Recomposer();
        }

        // Ce que la barre montre à l'instant, d'après l'outil en main, le dernier geste, le devis et la caserne du plan ; appliqué aussitôt.
        public CompositionDesOutils Recomposer()
        {
            if(Barre==null)return null;
            if(Cellule>=0)devisCaserne.Pas(Time.realtimeSinceStartupAsDouble);
            Composition=OutilsDeLaVille.Composer(new EtatDesOutils{Outil=Outil,Points=points.Count,Nature=NatureBatiment,Issue=issue,Texte=texteIssue,
                Devis=devisCaserne.Devis,AbsenceDuDevis=devisCaserne.Absence,Caserne=caserneDeposee?CaserneDeLaVille.Deposee:caserneDuPlan,RetourDemande=retourLance});
            Barre.Appliquer(Composition);
            return Composition;
        }
        void Dire(IssueDuGeste quoi,string texte){issue=quoi;texteIssue=texte;}
        // Un refus de l'outil, du relief ou du monde : la ligne de la barre le dit, le panneau de mise au point le garde.
        void Refuser(string texte){Dire(IssueDuGeste.Refus,texte);Afficher(texte);}
        void Deposee(string texte){Dire(IssueDuGeste.Depot,null);devisCaserne?.Relire();Afficher(texte);}

        // Valider joue le tracé de l'outil en main ; sans outil qui trace, rien.
        public void ValiderEnMain(){if(ModeParcelle)ValiderParcelle();else if(ModeEnceinte)ValiderEnceinte();else if(ModeRue)Valider();}
        // Le retour à la carte ; le bouton se grise dès qu'il est demandé.
        public void Retourner(){retourLance=true;commandes.Retour();}

        // Applique la décision du lancement (OuvertureDeLaCapitale), puis la rend. En ville, la cellule est
        // celle des lectures et des dépôts, et le panneau du lieu la suit ; aucun plan n'est lu ici, Ouvrir() le dessine.
        // Sinon, aucune cellule : l'absence garde sa cause mot pour mot, et le panneau du lieu s'éteint sans rien lire.
        // Le panneau peut manquer (la scène de l'oued n'en a pas).
        public Lecture<OuvertureDecidee> Lancer(string[] arguments,bool editeur,PanneauLieu panneau,long? remise=null)
        {
            carteLue=false;carte=null;
            var decision=OuvertureDeLaCapitale.Decider(arguments,editeur,remise,()=>AiguillageDeCapitale.Lire(Port,DelaiAiguillage));
            var mode=decision.Presente?decision.Donnees.Mode:(ModeDOuverture?)null;
            // La capitale du joueur a sa propre scène : le ksar lui passe sa cellule et s'efface.
            if(mode==ModeDOuverture.Ville&&decision.Donnees.SceneDeLaVille is string ville&&ville!=gameObject.scene.name)
            {
                Cellule=-1;erreurCellule=null;if(panneau)panneau.enabled=false;
                PassageALaCapitale.Remettre(ville,decision.Donnees.Cellule.Value);SceneManager.LoadScene(ville);
                return decision;
            }
            if(mode==ModeDOuverture.Ville)
            {
                Cellule=decision.Donnees.Cellule.Value;erreurCellule=null;
                plan??=new ClientPlan(Port,Delai);depot??=new ClientIntention(Port,Delai);
                if(panneau)panneau.Ouvrir(Cellule);
                return decision;
            }
            Cellule=-1;erreurCellule=mode==null?decision.Absence:CarteOuverte;
            if(panneau)panneau.enabled=false;
            // LaisseeALaCarte : OuvertureDeLaCarte change déjà de scène.
            if(mode==ModeDOuverture.Carte)SceneManager.LoadScene(decision.Donnees.Scene);
            return decision;
        }
        void OnDestroy(){depot?.Dispose();plan?.Dispose();depot=null;plan=null;}
        void Afficher(string texte)
        {
            Message=texte;
            // En mode parcelle, l'aide du mode suit toujours l'état, sous le message s'il y en a un.
            if(ModeParcelle)
                panneau.text=(texte==AideParcelle?"":texte+"\n")+"Parcelle le long d'une rue · "+points.Count+"/2 coin(s)\n"+AideParcelle;
            // De même en mode bâtiment.
            else if(ModeBatiment)
                panneau.text=(texte==AideBatiment?"":texte+"\n")+"Bâtiment : "+NatureBatiment+" · un clic sur une parcelle\n"+AideBatiment;
            // De même en mode caserne, avec son prix lu au monde.
            else if(ModeCaserne)
                panneau.text=(texte==AideCaserne?"":texte+"\n")+PrixDeLaCaserne()+"\n"+AideCaserne;
            // De même en mode enceinte.
            else if(ModeEnceinte)
                panneau.text=(texte==AideEnceinte?"":texte+"\n")+"Enceinte · "+points.Count+" coin(s)\n"+AideEnceinte+(Trace?"":"\n"+SansTrace);
            else
            {
                string etat="Terre battue, "+largeur.ToString("0.#")+" m"+(points.Count>0?" · "+points.Count+" point(s)":"");
                panneau.text=texte==Aide?etat+"\n"+Aide:texte+"\n"+etat;
            }
            if(reliefOuvert!=null)panneau.text+="\nRelief : "+reliefOuvert;
            panneau.text+="\n"+Gestes;
            TexteDesOutils=PourLeJoueur(panneau.text);
            // Après le bilan de l'ouverture, le panneau ne redit pas l'aide du tracé : le joueur la garde sous les yeux.
            if(!Aides.Any(a=>TexteDesOutils.Contains(a)))TexteDesOutils+="\n"+Aide;
            halo.text=panneau.text;
            Tracer();
        }
        // Le texte du panneau, lu par les épreuves mot pour mot, dit au joueur : les comptes de coins et de points avec leur unité,
        // le tick d'un reçu devient le jour suivant, et toute ligne de mise au point (bilans, numéros, ticks) reste au seul panneau.
        static readonly System.Text.RegularExpressions.Regex CoinsPoses=new(@"(\d+)(/2)? coin\(s\)"),PointsPoses=new(@"(\d+) point\(s\)"),
            TickDuRecu=new(@"au tick suivant \(après le tick \d+\)");
        public static string PourLeJoueur(string texte)=>string.Join("\n",texte.Split('\n').Select(ligne=>
        {
            ligne=CoinsPoses.Replace(ligne,m=>m.Groups[1].Value+(m.Groups[1].Value=="1"||m.Groups[1].Value=="0"?" coin posé":" coins posés")+(m.Groups[2].Success?" sur deux":""));
            ligne=PointsPoses.Replace(ligne,m=>m.Groups[1].Value+(m.Groups[1].Value=="1"?" point":" points"));
            return TickDuRecu.Replace(ligne,"au jour suivant");
        }).Select(ligne=>Aides.Contains(ligne)?ligne:TexteDuMonde.Refus(ligne)).Where(ligne=>!string.IsNullOrEmpty(ligne)));
        // Les aides des modes nomment des touches (« 1 : maison ») : ce ne sont pas des nombres du monde, elles se lisent telles quelles.
        static readonly string[] Aides={Aide,AideEnceinte,AideParcelle,AideBatiment,AideCaserne};        // Ce que le joueur a posé, dans le repère du plan : la rue point après point, le contour de l'enceinte (fermé dès
        // trois coins), ou la parcelle calculée (ses deux coins seuls tant que l'outil la refuse). Un point seul se voit :
        // il se trace en un trait de 2 m. Rien en mode bâtiment ou caserne, où le clic désigne une parcelle.
        public IReadOnlyList<(double x,double y)> SommetsDuTrace(out bool ferme)
        {
            ferme=false;
            if(ModeBatiment||ModeCaserne)return new (double x,double y)[0];
            if(ModeParcelle&&contourParcelle.Count>0){ferme=true;return contourParcelle.Select(p=>(p.X,p.Y)).ToArray();}
            if(points.Count==1)return new[]{(points[0].x-1,points[0].y),(points[0].x+1,points[0].y)};
            ferme=ModeEnceinte&&points.Count>2;
            return points.ToArray();
        }
        // Le tracé suit le sol : un sommet tous les 2 m, à 1 m au-dessus du terrain (repère (-x, sol, -y)).
        void Tracer()
        {
            if(!Trace)return;
            var t=roads.terrain;var s=new List<Vector3>();
            var sommets=SommetsDuTrace(out bool ferme);
            Vector3 Sol(double x,double y){var v=new Vector3((float)-x,0,(float)-y);v.y=t.SampleHeight(v)+t.transform.position.y+1;return v;}
            for(int i=0;i<(ferme?sommets.Count:sommets.Count-1);i++){var (ax,ay)=sommets[i];var (bx,by)=sommets[(i+1)%sommets.Count];int n=Math.Max(1,(int)Math.Ceiling(Math.Sqrt((bx-ax)*(bx-ax)+(by-ay)*(by-ay))/2));
                for(int k=0;k<n;k++)s.Add(Sol(ax+(bx-ax)*k/n,ay+(by-ay)*k/n));}
            if(!ferme&&sommets.Count>0){var (fx,fy)=sommets[sommets.Count-1];s.Add(Sol(fx,fy));}
            Trace.loop=ferme;Trace.positionCount=s.Count;Trace.SetPositions(s.ToArray());Trace.enabled=s.Count>0;
        }
        // Les TextMesh ne se dessinent plus et ne se placent plus : le cabinet de la ville écrit le texte. Gardée pour ses appelants.
        public void Placer(){}

        // La barre se recompose même piloté par le contrôle : les captures la photographient.
        void Update()
        {
            Recomposer();
            if(automatique)return;
            if(enAttente!=null&&Time.realtimeSinceStartupAsDouble>=prochaineLecture)
            {prochaineLecture=Time.realtimeSinceStartupAsDouble+PeriodeLecture;Attendre();}
            else if(enAttente==null&&Time.realtimeSinceStartupAsDouble>=prochainSuivi)
            {prochainSuivi=Time.realtimeSinceStartupAsDouble+PeriodeSuivi;Suivre();}
            var mouse=Mouse.current;var k=Keyboard.current;
            bool surUnBouton=UnityEngine.EventSystems.EventSystem.current!=null&&UnityEngine.EventSystems.EventSystem.current.IsPointerOverGameObject();
            if(mouse!=null&&mouse.leftButton.wasPressedThisFrame&&!surUnBouton)Clic(mouse.position.ReadValue());
            if(commandes.RetourDemande)commandes.Retour();
            if(k==null)return;
            // Les raccourcis de la barre, lus d'après sa table : la touche jouée est celle qu'écrit le bouton.
            foreach(var (geste,_,touche) in OutilsDeLaVille.Gestes)if(Touches[touche].Any(t=>k[t].wasPressedThisFrame))gestes[geste]();
            // Les chiffres suivent la position physique : sur un clavier AZERTY, la touche « & 1 », sans Maj.
            if(k.digit1Key.wasPressedThisFrame||k.numpad1Key.wasPressedThisFrame)EntrerBatiment(PoseDeBatiment.Natures[0]);
            if(k.digit2Key.wasPressedThisFrame||k.numpad2Key.wasPressedThisFrame)EntrerBatiment(PoseDeBatiment.Natures[1]);
            if(k.digit3Key.wasPressedThisFrame||k.numpad3Key.wasPressedThisFrame)EntrerBatiment(PoseDeBatiment.Natures[2]);
            if(k.eKey.wasPressedThisFrame)EntrerEnceinte();
            if(k.spaceKey.wasPressedThisFrame)commandes.Basculer();
        }

        public bool Clic(Vector2 ecran)
        {
            // Sans outil en main, le clic ne pose rien : la ligne de la barre invite à en choisir un.
            if(Outil==OutilDeLaVille.Aucun){Dire(IssueDuGeste.Aucune,null);Afficher(OutilsDeLaVille.SANS_OUTIL);return false;}
            var ray=view.ScreenPointToRay(ecran);
            if(!roads.terrain.GetComponent<TerrainCollider>().Raycast(ray,out var hit,10000)){Refuser("Ce point n'est pas sur le terrain.");return false;}
            // En mode bâtiment, le point désigne la parcelle ; il ne s'ajoute pas aux points.
            if(ModeBatiment){var (x,y)=roads.PointExact(hit.point);PoserBatiment(x,y);return true;}
            if(ModeCaserne){var (x,y)=roads.PointExact(hit.point);PoserCaserne(x,y);return true;}
            // Une parcelle n'a que deux coins : un clic de plus reprend le second.
            if(ModeParcelle&&points.Count>=2)points.RemoveAt(1);
            points.Add(roads.PointExact(hit.point));var (quoi,avis)=Avis();Dire(quoi,avis);Afficher(avis??(ModeParcelle?AideParcelle:ModeEnceinte?AideEnceinte:Aide));return true;
        }
        // Ce que l'outil pense du tracé en cours, avant tout dépôt : l'essai de la rue sur le relief dès deux points, la
        // parcelle des deux coins et son contour ; un avis s'il l'accepte, un refus sinon. Rien quand il n'a rien à dire.
        // Le monde reste le seul juge, à Valider.
        (IssueDuGeste,string) Avis()
        {
            contourParcelle=new PointLocal[0];
            if(ModeEnceinte||points.Count<2)return (IssueDuGeste.Aucune,null);
            if(!ModeParcelle)
            {
                var r=roads.Poser(new DesertRoads.Geste{id="joueur",revetement=Revetement,largeur=largeur,x=points.Select(p=>p.x).ToArray(),y=points.Select(p=>p.y).ToArray()},essai:true);
                return (r.acceptee?IssueDuGeste.Avis:IssueDuGeste.Refus,r.message);
            }
            if(erreurCellule!=null)return (IssueDuGeste.Aucune,null);
            var lu=plan.Lire(Cellule);
            if(!lu.Presente)return (IssueDuGeste.Aucune,null);
            var tracee=TraceDeParcelle.Calculer(lu.Plan,new PointLocal(points[0].x,points[0].y),new PointLocal(points[1].x,points[1].y));
            if(!tracee.Presente)return (IssueDuGeste.Refus,"Parcelle refusée par l'outil : "+tracee.Absence+". Un clic reprend le second coin, Annuler les deux.");
            contourParcelle=TraceDeParcelle.Contour(lu.Plan,tracee);
            return (IssueDuGeste.Avis,"Parcelle possible : "+TraceDeParcelle.Metres(tracee.FacadeM)+" de façade, "+TraceDeParcelle.Metres(tracee.ProfondeurM)+" de fond. Valider pour la déposer.");
        }
        // Rend la main sans outil : plus aucun mode, aucun point.
        public void Annuler(){ModeRue=false;ModeParcelle=false;NatureBatiment=null;ModeEnceinte=false;ModeCaserne=false;points.Clear();contourParcelle=new PointLocal[0];Recu=null;Dire(IssueDuGeste.Aucune,null);Afficher(Aide);}

        // L'outil Rue, points effacés.
        public void EntrerRue(){points.Clear();contourParcelle=new PointLocal[0];Recu=null;ModeRue=true;ModeParcelle=false;NatureBatiment=null;ModeEnceinte=false;ModeCaserne=false;Dire(IssueDuGeste.Aucune,null);Afficher(Aide);}

        // Le mode parcelle, coins effacés.
        public void EntrerParcelle(){points.Clear();contourParcelle=new PointLocal[0];Recu=null;Tracee=null;ModeRue=false;ModeParcelle=true;NatureBatiment=null;ModeEnceinte=false;ModeCaserne=false;Dire(IssueDuGeste.Aucune,null);Afficher(AideParcelle);}

        // Le mode bâtiment, pour la nature choisie. Elle n'est pas jugée ici : Calculer le fait au clic.
        public void EntrerBatiment(string nature){points.Clear();Recu=null;Pose=null;ModeRue=false;ModeParcelle=false;ModeEnceinte=false;ModeCaserne=false;NatureBatiment=nature;Dire(IssueDuGeste.Aucune,null);Afficher(AideBatiment);}

        // Le mode enceinte, coins effacés.
        public void EntrerEnceinte(){points.Clear();Recu=null;ModeRue=false;ModeParcelle=false;NatureBatiment=null;ModeEnceinte=true;ModeCaserne=false;Dire(IssueDuGeste.Aucune,null);Afficher(AideEnceinte);}

        // Le mode caserne : le devis se relit au monde pour que le panneau dise son prix, et celui du bouton au pas suivant.
        public void EntrerCaserne(){points.Clear();Recu=null;PoseCaserne=null;ModeRue=false;ModeParcelle=false;NatureBatiment=null;ModeEnceinte=false;ModeCaserne=true;LireDevis();devisCaserne?.Relire();Dire(IssueDuGeste.Aucune,null);Afficher(AideCaserne);}

        // La maison du joueur, servie par /monde ; null avec la cause de son absence.
        string MaisonDuJoueur(out string absence)
        {
            using var client=new ClientMonde(Port,Delai);var lu=client.LireAvecMaison();
            absence=!lu.Presente?lu.Absence:lu.Donnees.MaisonDuJoueur==null?"aucune maison choisie":null;
            return absence==null?lu.Donnees.MaisonDuJoueur:null;
        }

        // Le devis de la levée de la maison du joueur : la caserne, son prix et le refus de son dépôt aujourd'hui.
        void LireDevis()
        {
            DevisDeLaLevee=null;AbsenceDuDevis=null;
            string maison=MaisonDuJoueur(out var absence);
            if(maison==null){AbsenceDuDevis=absence;return;}
            using var client=new ClientGuerre(Port,Delai);var lu=client.LireOrdres(maison,null);
            if(!lu.Presente)AbsenceDuDevis=lu.Absence;
            else if(lu.Donnees.Levee.Batiment==null)AbsenceDuDevis="la capitale est hors de la carte";
            else DevisDeLaLevee=lu.Donnees.Levee;
        }

        // Le prix servi par le monde, écrit par TexteDuMonde ; la vue ne le calcule pas. Le refus du monde suit, tel quel.
        string PrixDeLaCaserne()
        {
            if(DevisDeLaLevee==null)return "Prix de la caserne non lu : "+(AbsenceDuDevis??"aucun devis");
            var b=DevisDeLaLevee.Batiment;
            string prix=b.Nom+" : "+TexteDuMonde.Jours(b.Journees)+" de travail, "+TexteDuMonde.Nombre(b.BrasParJour)+" bras par jour, "
                +TexteDuMonde.Masse(b.CoutKg)+" de grain · grenier : "+TexteDuMonde.Masse(DevisDeLaLevee.GrainLibreKg);
            // Le refus du dépôt, tel que le monde l'écrit, reste au panneau de mise au point : le joueur lit le bouton de la caserne.
            return b.Refus==null?prix:prix+"\nRefus du dépôt : "+b.Refus;
        }

        // Forme la caserne sur la parcelle sous le point pour la maison du joueur, puis la dépose au monde, seul juge (parcelle
        // en chantier ou prise, grenier, terres). Elle se dessine au tick suivant. L'outil reste en mode caserne ; le devis se relit.
        void PoserCaserne(double x,double y)
        {
            Recu=null;PoseCaserne=null;
            if(erreurCellule!=null){Refuser(erreurCellule);return;}
            string maison=MaisonDuJoueur(out var absence);
            if(maison==null){Refuser("Pas de maison du joueur : "+absence);return;}
            var lu=plan.Lire(Cellule);
            if(!lu.Presente){Refuser("Pas de plan : "+lu.Absence);return;}
            PoseCaserne=PoseDeCaserne.Calculer(lu.Plan,new PointLocal(x,y),maison);
            if(!PoseCaserne.Presente){Refuser("Caserne refusée par l'outil : "+PoseCaserne.Absence);return;}
            Recu=depot.Deposer(PoseCaserne.IntentionJson);
            LireDevis();
            if(Recu.Acceptee)
            {
                enAttente=Recu;caserneDeposee=true;
                Deposee("Caserne déposée au monde : son chantier s'ouvre au tick suivant (après le tick "+Recu.AppliqueeAuTick.Value.ToString(CultureInfo.InvariantCulture)+").");
            }
            else Refuser(Recu.Presente?"Le monde refuse la caserne : "+Recu.Erreur:"Pas de reçu : "+Recu.Absence);
        }

        // Dépose le contour au monde, seul juge (croisement, place, terres). Rien n'est dessiné ici : Attendre
        // dessine l'enceinte au tick suivant. Rend le reçu, null hors du mode enceinte, faute de coins ou de cellule.
        public RecuIntention ValiderEnceinte()
        {
            if(!ModeEnceinte)return null;
            if(points.Count<3){Refuser("Il faut au moins trois coins.");return null;}
            Recu=null;Derniers=points.ToArray();points.Clear();
            if(erreurCellule!=null){Refuser(erreurCellule);return null;}
            Recu=depot.Deposer(IntentionEnceinte(Derniers));
            if(Recu.Acceptee){enAttente=Recu;Deposee("Enceinte déposée au monde : elle se dessine au tick suivant (après le tick "+Recu.AppliqueeAuTick.Value.ToString(CultureInfo.InvariantCulture)+").");}
            else Refuser(Recu.Presente?"Le monde refuse l'enceinte : "+Recu.Erreur:"Pas de reçu : "+Recu.Absence);
            return Recu;
        }
        // Sans `maison` (le service met celle du joueur) ni `foyers` (1 par défaut).
        public string IntentionEnceinte(IReadOnlyList<(double x,double y)> coins)=>"{\"type\":\"tracer_enceinte\",\"cell\":"+Cellule.ToString(CultureInfo.InvariantCulture)
            +",\"points\":["+string.Join(",",coins.Select(c=>"["+c.x.ToString("R",CultureInfo.InvariantCulture)+","+c.y.ToString("R",CultureInfo.InvariantCulture)+"]"))+"]}";

        // Calcule la parcelle des deux coins, puis la dépose au monde, qui reste le seul juge.
        // Le terrain ne bouge pas ici : la parcelle se dessine dans Attendre, d'après le plan du tick suivant.
        // Rend le calcul de l'outil, null hors du mode parcelle ou faute de coins, de cellule ou de plan.
        public ParcelleTracee ValiderParcelle()
        {
            if(!ModeParcelle)return null;
            if(points.Count<2){Refuser("Il faut deux coins.");return null;}
            Recu=null;
            var (x1,y1)=points[0];var (x2,y2)=points[1];points.Clear();contourParcelle=new PointLocal[0];
            if(erreurCellule!=null){Refuser(erreurCellule);return null;}
            var lu=plan.Lire(Cellule);
            if(!lu.Presente){Refuser("Pas de plan : "+lu.Absence);return null;}
            Tracee=TraceDeParcelle.Calculer(lu.Plan,new PointLocal(x1,y1),new PointLocal(x2,y2));
            // Une parcelle que l'outil refuse n'atteint jamais le monde.
            if(!Tracee.Presente){Refuser("Parcelle refusée par l'outil : "+Tracee.Absence);return Tracee;}
            Recu=depot.Deposer(Tracee.IntentionJson);
            if(Recu.Acceptee)
            {
                enAttente=Recu;
                Deposee("Parcelle déposée au monde : elle se dessine au tick suivant (après le tick "+Recu.AppliqueeAuTick.Value.ToString(CultureInfo.InvariantCulture)+").");
            }
            else Refuser(Recu.Presente?"Le monde refuse la parcelle : "+Recu.Erreur:"Pas de reçu : "+Recu.Absence);
            return Tracee;
        }

        // Forme la pose sur la parcelle sous le point, puis la dépose au monde, qui reste le seul juge
        // (« parcelle déjà bâtie » est son refus, pas celui de l'outil). La pièce se dessine dans Attendre, au
        // tick suivant. L'outil reste en mode bâtiment, avec la même nature.
        void PoserBatiment(double x,double y)
        {
            Recu=null;Pose=null;
            if(erreurCellule!=null){Refuser(erreurCellule);return;}
            var lu=plan.Lire(Cellule);
            if(!lu.Presente){Refuser("Pas de plan : "+lu.Absence);return;}
            Pose=PoseDeBatiment.Calculer(lu.Plan,new PointLocal(x,y),NatureBatiment);
            // Une pose que l'outil refuse n'atteint jamais le monde.
            if(!Pose.Presente){Refuser("Bâtiment refusé par l'outil : "+Pose.Absence);return;}
            Recu=depot.Deposer(Pose.IntentionJson);
            if(Recu.Acceptee)
            {
                enAttente=Recu;
                Deposee("Bâtiment déposé au monde : "+Pose.Nature+" sur la parcelle "+Pose.Parcelle.ToString(CultureInfo.InvariantCulture)
                    +", dessiné au tick suivant (après le tick "+Recu.AppliqueeAuTick.Value.ToString(CultureInfo.InvariantCulture)+").");
            }
            else Refuser(Recu.Presente?"Le monde refuse le bâtiment : "+Recu.Erreur:"Pas de reçu : "+Recu.Absence);
        }

        // Essaie la route sur le relief, puis la dépose au monde. Le terrain ne bouge pas ici :
        // la route se dessine dans Attendre, d'après le plan du tick suivant. Rend le résultat de l'essai.
        public DesertRoads.Resultat Valider()
        {
            if(points.Count<2){Refuser("Il faut au moins deux points.");return null;}
            Recu=null;Posees.Clear();
            var g=new DesertRoads.Geste{id="joueur",revetement=Revetement,largeur=largeur,x=points.Select(p=>p.x).ToArray(),y=points.Select(p=>p.y).ToArray()};
            Derniers=points.ToArray();points.Clear();
            var r=roads.Poser(g,essai:true);
            // Une route que le relief refuse n'atteint jamais le monde.
            if(!r.acceptee){Refuser(r.message);return r;}
            if(erreurCellule!=null){Refuser(erreurCellule);return r;}
            var lu=plan.Lire(Cellule);
            if(!lu.Presente){Refuser("Pas de plan : "+lu.Absence);return r;}
            Recu=depot.Deposer(Intention(g));
            if(Recu.Acceptee)
            {
                enAttente=Recu;
                Deposee("Route déposée au monde : elle se trace au tick suivant (après le tick "+Recu.AppliqueeAuTick.Value.ToString(CultureInfo.InvariantCulture)+").");
            }
            else Refuser(Recu.Presente?"Le monde refuse la route : "+Recu.Erreur:"Pas de reçu : "+Recu.Absence);
            return r;
        }

        // Formée à la main : les nombres en culture invariante, au format "R" (aller-retour exact).
        // Publique : le contrôle du relancement et la capture forment leurs dépôts avec elle.
        public string Intention(DesertRoads.Geste g)
        {
            string N(double v)=>v.ToString("R",CultureInfo.InvariantCulture);
            var s=new StringBuilder("{\"type\":\"tracer_route\",\"cell\":").Append(Cellule.ToString(CultureInfo.InvariantCulture)).Append(",\"points\":[");
            for(int i=0;i<g.x.Length;i++)s.Append(i>0?",":"").Append('[').Append(N(g.x[i])).Append(',').Append(N(g.y[i])).Append(']');
            return s.Append("],\"largeur_m\":").Append(N(g.largeur)).Append('}').ToString();
        }

        // Après le tick qui a appliqué le dépôt, dessine chaque rue du plan encore jamais essayée,
        // de tout auteur, dans l'ordre du plan. Faux tant que ce tick n'est pas publié.
        public bool Attendre()
        {
            if(enAttente==null||plan==null)return false;
            var lu=plan.Lire(Cellule);
            if(!lu.Presente||lu.Plan.Tick<=enAttente.AppliqueeAuTick.Value)return false;
            var essais=Dessiner(lu.Plan);Posees.AddRange(essais);
            if(ModeCaserne)LireDevis();
            // Le dépôt est au plan : la ligne revient au geste suivant, sauf si le relief refuse la rue qu'il a tracée.
            var refusee=essais.FirstOrDefault(e=>!e.resultat.acceptee);
            Dire(refusee.resultat!=null?IssueDuGeste.Refus:IssueDuGeste.Aucune,refusee.resultat!=null?"Rue refusée par le relief : "+refusee.resultat.message:null);
            caserneDeposee=false;devisCaserne?.Relire();
            // Une rue neuve a pu changer le sol sous les parcelles : toutes sont redessinées.
            Afficher(Bilan("Après le tick "+lu.Plan.Tick.ToString(CultureInfo.InvariantCulture)+" : "+essais.Count(e=>e.resultat.acceptee)+" rue(s) neuve(s) posée(s).",essais)
                +"\n"+DessinerParcelles(lu.Plan)+"\n"+DessinerBatiments(lu.Plan));
            enAttente=null;
            return true;
        }

        // Hors d'un dépôt : relit le plan et, si ce qu'il montre a changé depuis le dernier dessin (une rue neuve, une parcelle
        // achevée, un bâtiment ou l'enceinte passés à l'étape suivante), redessine la ville comme Attendre. Vrai s'il a redessiné.
        public bool Suivre()
        {
            if(erreurCellule!=null||plan==null||etatDessine==null)return false;
            var lu=plan.Lire(Cellule);
            if(!lu.Presente||EtatDuPlan(lu.Plan)==etatDessine)return false;
            var essais=Dessiner(lu.Plan);Posees.AddRange(essais);
            if(ModeCaserne)LireDevis();
            Afficher(Bilan("Au tick "+lu.Plan.Tick.ToString(CultureInfo.InvariantCulture)+" : "+essais.Count(e=>e.resultat.acceptee)+" rue(s) neuve(s) posée(s).",essais)
                +"\n"+DessinerParcelles(lu.Plan)+"\n"+DessinerBatiments(lu.Plan));
            return true;
        }

        // Ce qu'un dessin montre du plan, et rien d'autre : le travail qui avance sans changer d'étape ne redessine rien.
        static string EtatDuPlan(PlanLu p)
        {
            var s=new StringBuilder();
            foreach(var r in p.Rues)s.Append('r').Append(r.Identifiant).Append(';');
            foreach(var x in p.Parcelles)s.Append('p').Append(x.Identifiant).Append(x.EnChantier?'c':'a').Append(';');
            foreach(var b in p.Batiments)s.Append('b').Append(b.Identifiant).Append(LectureDuBatiment.Etape(b)).Append(';');
            foreach(var b in p.BatimentsDeProvince)s.Append('v').Append(b.Identifiant).Append(':').Append(b.Parcelle).Append(LectureDuBatiment.Etape(b)).Append(';');
            if(p.Enceinte!=null)s.Append('e').Append(PansDeLEnceinte.Etape(p.Enceinte)).Append(p.Portes.Count);
            return s.ToString();
        }

        // La ville d'après le plan, sur une copie vierge du terrain. Appelée au lancement ;
        // un dépôt en attente n'est pas touché. Faux, terrain inchangé, si la cellule, le plan ou les
        // paramètres des routes manquent : l'absence est affichée, jamais devinée.
        public bool Ouvrir()
        {
            if(erreurCellule!=null){Afficher(erreurCellule);return false;}
            if(!PreparerOuverture(Cellule,"Pas de plan à l'ouverture : ",false))return false;
            return true;
        }

        // La ville d'une autre cellule, sur une copie vierge du terrain, par le dessin d'Ouvrir(). Le port reste
        // celui du service local. Faux, sans rien changer ni dessiner, si la cellule est invalide, son plan absent ou les
        // paramètres des routes manquants : l'absence est affichée, jamais remplacée par un plan de secours.
        public bool Ouvrir(long cellule)
        {
            string c=cellule.ToString(CultureInfo.InvariantCulture);
            if(cellule<0){Afficher("Cellule "+c+" invalide : un cell_id entier positif ou nul attendu.");return false;}
            plan??=new ClientPlan(Port,Delai);depot??=new ClientIntention(Port,Delai);
            if(!PreparerOuverture(cellule,"Pas de plan pour la cellule "+c+" : ",true))return false;
            return true;
        }

        // Carte, relief, plan et paramètres avant la remise à zéro : un refus garde la ville précédente.
        bool PreparerOuverture(long cellule,string prefixePlan,bool changer)
        {
            string c=cellule.ToString(CultureInfo.InvariantCulture);
            if(!carteLue){using(var client=new ClientCarte(Port,ClientCarte.DelaiMinimal))carte=client.Lire();carteLue=true;}
            if(carte==null||!carte.Presente){Afficher("Cellule "+c+" : carte indisponible : "+(carte==null?"lecture absente":carte.Absence));return false;}
            var cell=carte.Carte.Cellules.FirstOrDefault(x=>x.CellId==cellule);
            if(cell==null){Afficher("Cellule "+c+" absente de la carte.");return false;}
            if(string.IsNullOrEmpty(cell.Relief)){Afficher("Cellule "+c+" : relief absent.");return false;}
            var lu=plan.Lire(cellule);
            if(!lu.Presente){Afficher(prefixePlan+lu.Absence);return false;}
            if(!LireParametres(out var parametres))return false;
            if(!roads.ResoudreRelief(parametres.parametres,cell.Relief,out var facteur,out var cause)){Afficher("Cellule "+c+" : "+cause);return false;}
            if(changer){if(cellule!=Cellule)passants?.Retirer();Cellule=cellule;erreurCellule=null;points.Clear();ModeRue=false;caserneDeposee=false;Dire(IssueDuGeste.Aucune,null);ModeParcelle=false;NatureBatiment=null;ModeEnceinte=false;ModeCaserne=false;Recu=null;enAttente=null;Posees.Clear();Derniers=new (double,double)[0];Tracee=null;Pose=null;PoseCaserne=null;}
            Ouverture.Clear();essayees.Clear();TickOuverture=-1;
            roads.AppliquerRelief(facteur,cell.Relief);reliefOuvert=cell.Relief;
            DessinerOuverture(lu.Plan,parametres);
            return true;
        }

        bool LireParametres(out DesertRoads.Gestes parametres)
        {
            try{parametres=DesertRoads.Lire(roads.implantation);return true;}
            catch(InvalidOperationException e){parametres=null;Afficher(e.Message);return false;}
        }

        void DessinerOuverture(PlanLu lu,DesertRoads.Gestes parametres)
        {
            roads.Preparer(parametres.parametres,parametres.graine);
            Ouverture.AddRange(Dessiner(lu));TickOuverture=lu.Tick;
            // Les parcelles après les rues : leur sol est celui de la copie où les rues sont posées.
            Afficher(Bilan("Plan du tick "+TickOuverture.ToString(CultureInfo.InvariantCulture)+" : "+Ouverture.Count(e=>e.resultat.acceptee)+" rue(s) posée(s).",Ouverture)
                +"\n"+DessinerParcelles(lu)+"\n"+DessinerBatiments(lu));
        }

        // Relit le plan et redessine ses parcelles, sans toucher aux rues. Faux, parcelles
        // inchangées, si la cellule est en erreur ou le plan absent. Jamais appelée périodiquement.
        public bool Rafraichir()
        {
            if(erreurCellule!=null){Afficher(erreurCellule);return false;}
            var lu=plan.Lire(Cellule);
            if(!lu.Presente){Afficher("Pas de plan : "+lu.Absence);return false;}
            if(ModeCaserne)LireDevis();
            Afficher("Plan du tick "+lu.Plan.Tick.ToString(CultureInfo.InvariantCulture)+" : "+DessinerParcelles(lu.Plan)+"\n"+DessinerBatiments(lu.Plan));
            return true;
        }

        // Remplace Parcelles par le dessin du plan. Rend la ligne du panneau, puis une ligne par parcelle refusée.
        string DessinerParcelles(PlanLu lu)
        {
            if(parcelles==null)return erreurParcelles;
            Parcelles.Clear();Parcelles.AddRange(parcelles.Dessiner(lu.Parcelles));
            return string.Join("\n",new[]{"Parcelles : "+Parcelles.Count(p=>p.etat=="cordeau")+" en chantier, "+Parcelles.Count(p=>p.etat=="bornes")+" achevée(s)."}
                .Concat(Parcelles.Where(p=>p.etat=="refusee").Select(p=>p.message)));
        }

        // Remplace Batiments par le dessin du plan, après les parcelles (sur le sol où les rues sont
        // posées). Rend la ligne du panneau, puis une ligne par bâtiment refusé.
        string DessinerBatiments(PlanLu lu)
        {
            etatDessine=EtatDuPlan(lu);
            // La caserne du plan, pour son bouton : en chantier ou bâtie, elle ne se propose plus.
            var caserne=lu.BatimentsDeProvince.FirstOrDefault(b=>b.Nature==PoseDeCaserne.Nature);
            caserneDuPlan=caserne==null?CaserneDeLaVille.Aucune:caserne.EnChantier?CaserneDeLaVille.EnChantier:CaserneDeLaVille.Batie;
            if(batiments==null)return erreurBatiments;
            Batiments.Clear();Batiments.AddRange(batiments.Dessiner(lu.Batiments,lu,BatimentsDeProvince));
            PiecesAvantMaisons=batiments.Racine.childCount;EmpreinteAvantMaisons=batiments.Empreinte;
            string rendu=string.Join("\n",new[]{"Bâtiments : "+Batiments.Count(b=>b.etat=="piquets")+" aux piquets, "+Batiments.Count(b=>b.etat=="murs")+" aux murs, "+Batiments.Count(b=>b.etat=="fini")+" fini(s)."}
                .Concat(Batiments.Where(b=>b.etat=="refusee").Select(b=>b.message))
                .Concat(BatimentsDeProvince.Where(b=>b.etat!="sans_parcelle").Select(b=>DeProvince(lu,b))))+"\n"+rues1400.Dessiner(lu.Base)+"\n"+maisons.Dessiner(lu.Base);
            string mur=enceinte!=null?enceinte.Dessiner(lu.Enceinte,lu.Portes):lu.Enceinte!=null?erreurEnceinte:"";
            return string.IsNullOrEmpty(mur)?rendu:rendu+"\n"+mur;
        }

        // La ligne d'un bâtiment de province dessiné : son nom, son étape et le travail servi par le monde, ou son refus.
        static string DeProvince(PlanLu lu,(long identifiant,string etat,string message) dessin)
        {
            if(dessin.etat=="refusee")return dessin.message;
            var b=lu.BatimentsDeProvince.First(x=>x.Identifiant==dessin.identifiant);
            string nom=char.ToUpperInvariant(b.Nature[0])+b.Nature.Substring(1);
            if(!b.EnChantier)return nom+" : chantier achevé.";
            return nom+" : "+(dessin.etat=="piquets"?"aux piquets":"aux murs")+", "+TexteDuMonde.Jours(b.TravailFourni)+" de travail sur "+TexteDuMonde.Jours(b.TravailRequis)+".";
        }

        // Pose en terre battue, dans l'ordre du plan, chaque rue jamais essayée dans la session, aux
        // points et à la largeur du plan. Rend ce qu'elle a essayé, posé ou refusé.
        List<(long identifiant,DesertRoads.Resultat resultat)> Dessiner(PlanLu lu)
        {
            var essais=new List<(long identifiant,DesertRoads.Resultat resultat)>();
            foreach(var rue in lu.Rues.Where(u=>!essayees.Contains(u.Identifiant)))
            {
                var r=roads.Poser(new DesertRoads.Geste{id="plan_"+rue.Identifiant.ToString(CultureInfo.InvariantCulture),revetement=Revetement,largeur=rue.LargeurM,
                    x=rue.Points.Select(p=>p.X).ToArray(),y=rue.Points.Select(p=>p.Y).ToArray()});
                essayees.Add(rue.Identifiant);essais.Add((rue.Identifiant,r));
            }
            return essais;
        }

        // La ligne de tête, puis une ligne par rue que le relief refuse : elle reste au plan, l'écran la nomme.
        static string Bilan(string tete,IEnumerable<(long identifiant,DesertRoads.Resultat resultat)> essais)
            =>string.Join("\n",new[]{tete}.Concat(essais.Where(e=>!e.resultat.acceptee)
                .Select(e=>"Rue "+e.identifiant.ToString(CultureInfo.InvariantCulture)+" refusée par le relief : "+e.resultat.message)));
    }
}
