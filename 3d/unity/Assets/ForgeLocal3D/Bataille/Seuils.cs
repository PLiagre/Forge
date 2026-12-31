using System;
using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Une ouverture qu'on se dispute : la troupe qui la garde, et celles qui veulent entrer, la première dans l'ouverture, les autres derrière elle.
    public sealed class Seuil
    {
        public readonly Entree Entree; public int Garde { get; internal set; } = -1; public readonly List<int> Dehors = new List<int>();
        internal int vu; internal readonly int[] vus; internal readonly List<int> battent = new List<int>(), contre = new List<int>(); internal float avant, apres; // depuis quel pas on y a vu chacun ; à cet intervalle, ceux du dehors qui s'y battent, et contre qui
        internal Seuil(in Entree entree, int troupes) { Entree = entree; vus = new int[troupes]; }
        public float Recul(float part) => math.lerp(avant, apres, part); // de combien de mètres la ligne est passée du côté de la ville, à cette part de l'intervalle
    }

    // Qui se bat là où l'on entre. Le monde y joint deux rectangles, l'un devant les murs, l'autre derrière, à vingt mètres l'un de l'autre et par à-coups ; les hommes, eux, se retrouvent de part et
    // d'autre d'une même ligne, en haut de l'éboulis ou au bout du passage de la porte, et la même troupe y reste d'un pas à l'autre. La ligne recule du côté où l'on tombe le plus.
    public sealed class Seuils
    {
        const int PATIENCE = 5, COMPTE = 6;              // combien de pas on y garde sa place sans s'y battre ; sur combien on compte ceux qui tombent
        const float SUR_PLACE = 8, LOIN = 60, RECUL = 2.4f; // à combien d'une ouverture se tient le milieu de la troupe qui la garde ; au-delà de quoi l'on n'est plus devant ; ce que la ligne avance ou recule, au plus

        readonly Film film; readonly PlaceDeCombat place; readonly bool[] assaillant; readonly List<Seuil> seuils = new List<Seuil>(); readonly List<Seuil[]> histoire = new List<Seuil[]>(); int fait = -1;

        public Seuils(Film film, PlaceDeCombat place, bool[] assaillant) { this.film = film; this.place = place; this.assaillant = assaillant; }

        // Prépare l'intervalle qui part du pas `k`. Un film pris en route se refait depuis son début.
        public void Preparer(int k) { if (k < fait) { fait = -1; seuils.Clear(); histoire.Clear(); } for (; fait < k; fait++) Avancer(fait + 1); }

        // L'ouverture où cette troupe se presse, à cet intervalle ou à un autre qui est passé ; nulle sinon.
        public Seuil De(int troupe) => Alors(troupe, fait); public Seuil Alors(int troupe, int k) => k < 0 || k > fait ? null : histoire[k][troupe];
        // Combien de troupes passeront avant elle par l'ouverture qu'elle attend ; 0 pour celle qui s'y bat, −1 quand elle n'en attend aucune.
        public int Rang(int troupe, out Seuil seuil) { foreach (var s in seuils) { int r = s.Dehors.IndexOf(troupe); if (r >= 0) { seuil = s; return r; } } seuil = null; return -1; }

        static bool Est(LieuDeTroupe lieu, in EtatDeTroupe a, in EtatDeTroupe b) => a.Lieu == lieu && b.Lieu == lieu && b.Hommes > 0 && b.Attitude < Attitude.Deroute;

        void Avancer(int k)
        {
            var a = film.Pas(k).Troupes; var b = film.Pas(math.min(k + 1, film.Dernier)).Troupes; var ici = new Seuil[assaillant.Length]; histoire.Add(ici); if (film.Pas(k).Place == null) return;
            foreach (var e in place.Entrees(film.Pas(k).Place)) if (!seuils.Exists(s => s.Entree.breche == e.breche && s.Entree.rang == e.rang)) seuils.Add(new Seuil(e, assaillant.Length));
            foreach (var s in seuils) { s.battent.Clear(); s.contre.Clear(); }
            for (int i = 0; i < b.Length; i++)
            {
                if (!assaillant[i] || !Est(LieuDeTroupe.Dehors, a[i], b[i]) || b[i].Attitude != Attitude.Melee || b[i].Echelles > 0) continue; int c = Contre(i, b); if (c < 0) continue; Seuil la = null; float pres = LOIN;
                foreach (var s in seuils) { float d = math.distance(b[i].Place, s.Entree.dehors); if (d < pres) { pres = d; la = s; } } if (la == null) continue; la.battent.Add(i); if (!la.contre.Contains(c)) la.contre.Add(c); foreach (var s in seuils) if (s != la) s.Dehors.Remove(i);
            }
            foreach (var s in seuils)
            {
                Garder(s, k, a, b); if (s.Garde >= 0) ici[s.Garde] = s;
                s.battent.Sort((x, y) => math.distance(b[x].Place, s.Entree.dehors).CompareTo(math.distance(b[y].Place, s.Entree.dehors))); foreach (int i in s.battent) { s.vus[i] = k; if (!s.Dehors.Contains(i)) s.Dehors.Add(i); }
                s.Dehors.RemoveAll(i => !Est(LieuDeTroupe.Dehors, a[i], b[i]) || k - s.vus[i] > PATIENCE || math.distance(b[i].Place, s.Entree.dehors) > LOIN); if (s.Dehors.Count > 0) ici[s.Dehors[0]] = s;
                float dedans = s.Garde < 0 ? 0 : Tombes(s.Garde, k), dehors = 0; foreach (int i in s.Dehors) dehors += Tombes(i, k); s.avant = s.apres; s.apres = s.Garde < 0 ? s.Dehors.Count > 0 ? RECUL : 0 : RECUL * (dedans - dehors) / (dedans + dehors + COMPTE);
            }
        }

        // Celui des défenseurs que cette troupe combat par-dessus le mur : celui qu'elle vise, sinon celui qui la vise ; −1 si aucun n'est dans les murs.
        int Contre(int i, EtatDeTroupe[] b)
        {
            bool Dans(int j) => j >= 0 && j < b.Length && !assaillant[j] && b[j].Lieu == LieuDeTroupe.Dedans && b[j].Hommes > 0; if (Dans(b[i].Cible)) return b[i].Cible; for (int j = 0; j < b.Length; j++) if (Dans(j) && b[j].Attitude == Attitude.Melee && b[j].Cible == i) return j; return -1;
        }

        // Qui garde cette ouverture : celle qui s'y bat ou qui se tient derrière ; la même tant qu'elle y est, sinon la plus proche.
        void Garder(Seuil s, int k, EtatDeTroupe[] a, EtatDeTroupe[] b)
        {
            // Rien ne l'appelle ailleurs : elle attend, elle tire, ou celui qu'elle vient de repousser fuit déjà devant les murs.
            bool Reste(int i) => b[i].Attitude == Attitude.Immobile || b[i].Attitude == Attitude.Tir || b[i].Attitude == Attitude.Melee && (b[i].Cible < 0 || b[b[i].Cible].Lieu == LieuDeTroupe.Dehors);
            bool Tient(int i) => Est(LieuDeTroupe.Dedans, a[i], b[i]) && (s.contre.Contains(i) || Reste(i) && math.distance(b[i].Place, s.Entree.dedans) < SUR_PLACE);
            int g = s.Garde; if (g >= 0 && Tient(g)) { s.vu = k; return; } if (g >= 0 && s.contre.Count == 0 && Est(LieuDeTroupe.Dedans, a[g], b[g]) && k - s.vu <= PATIENCE && Reste(g)) return;
            s.Garde = -1; s.vu = k; float pres = float.MaxValue; for (int i = 0; i < b.Length; i++) if (!assaillant[i] && Tient(i) && !seuils.Exists(q => q != s && q.Garde == i)) { float d = math.distance(b[i].Place, s.Entree.dedans) + (s.contre.Contains(i) ? 0 : 1e3f); if (d < pres) { pres = d; s.Garde = i; } }
        }

        float Tombes(int i, int k) { var y = film.Pas(math.min(k + 1, film.Dernier)).Troupes[i]; var x = film.Pas(math.max(0, k + 1 - COMPTE)).Troupes[i]; return y.Morts + y.Blesses - x.Morts - x.Blesses; }
    }

    // Où se tiennent ceux qui se pressent à une ouverture : de front sur la ligne où l'on se joint, puis derrière, de proche en proche, partout où rien n'arrête un homme.
    public static class Postes
    {
        const float LARGE = 40, MAILLE = 0.5f, AISE = 0.45f, PREMIER = 0.67f; // jusqu'où l'on cherche ; le côté d'une case ; ce qu'il faut de libre autour d'un homme ; du premier rang à la ligne
        const int COTE = 2 * (int)(LARGE / MAILLE) + 1, FOND = (int)(LARGE / MAILLE) + 1, DROIT = 5, BIAIS = 7, DE_FRONT = 6; // d'une case à sa voisine, en dixièmes de mètre ; ceux d'un rang avancent chacun derrière le sien, et un rang en compte au moins tant

        // Range `combien` places pour des hommes qui regardent vers `vers`, de la plus proche de la ligne à la plus lointaine : où, depuis le milieu de la ligne, et leur cap. `demi` : la moitié de la
        // ligne ; `entre`, `ecart` : d'un homme à son voisin, et à celui de derrière. Rend combien se tiennent de front ; `fond` : à combien de la ligne est le dernier.
        public static int Ranger(in Ecarts sol, float2 ligne, float2 vers, float demi, float entre, float ecart, int combien, Action<int, float3> poser, out float fond)
        {
            float2 droite = Rangs.Droite(vers); float2 Ou(float x, float z) => droite * x - vers * z; var loin = new int[COTE * FOND]; var libre = new bool[COTE * FOND]; for (int j = 0, c = 0; j < FOND; j++) for (int i = 0; i < COTE; i++, c++) { loin[c] = int.MaxValue; libre[c] = sol.Loin(ligne + Ou((i - COTE / 2) * MAILLE, j * MAILLE), out _) >= AISE; }
            var seaux = new List<int>[8]; for (int k = 0; k < 8; k++) seaux[k] = new List<int>(); void Atteindre(int c, int d) { if (d < loin[c]) { loin[c] = d; seaux[d & 7].Add(c); } }
            int bord = (int)(demi / MAILLE); for (int i = -bord; i <= bord; i++) if (libre[COTE / 2 + i]) Atteindre(COTE / 2 + i, 0); if (seaux[0].Count == 0) Atteindre(COTE / 2, 0);
            // De proche en proche : une case ne se vide que lorsqu'aucune plus courte ne peut plus l'atteindre.
            for (int d = 0, vides = 0; vides < 8; d++)
            {
                var s = seaux[d & 7]; if (s.Count == 0) { vides++; continue; } vides = 0; foreach (int c in s)
                {
                    if (loin[c] != d) continue; int x = c % COTE, z = c / COTE; for (int j = math.max(0, z - 1); j <= math.min(FOND - 1, z + 1); j++) for (int i = math.max(0, x - 1); i <= math.min(COTE - 1, x + 1); i++) if (libre[j * COTE + i]) Atteindre(j * COTE + i, d + (i == x || j == z ? DROIT : BIAIS));
                }
                s.Clear();
            }

            var places = new List<float3>(); int front = 0; for (int r = 0; PREMIER + r * ecart < LARGE; r++) for (int c = -(int)(LARGE / entre); c < LARGE / entre; c++)
            {
                float x = (c + (r & 1) * 0.5f) * entre, z = PREMIER + r * ecart; if (math.abs(x) > LARGE) continue; int d = loin[(int)math.round(z / MAILLE) * COTE + COTE / 2 + (int)math.round(x / MAILLE)]; if (d == int.MaxValue || sol.Loin(ligne + Ou(x, z), out _) < AISE) continue; places.Add(new float3(d, x, z)); if (r == 0 && math.abs(x) <= demi + entre / 2) front++;
            }
            places.Sort((p, q) => p.x != q.x ? p.x.CompareTo(q.x) : p.y.CompareTo(q.y)); front = math.max(front, DE_FRONT); int trouvees = math.min(places.Count, combien); fond = 0;
            // Par rangs, de gauche à droite : qui avance d'un rang prend la place de celui qu'il a devant lui.
            for (int k = 0; k < trouvees; k += front) places.Sort(k, math.min(front, trouvees - k), Comparer<float3>.Create((p, q) => Cote(new float2(p.y, p.z)).CompareTo(Cote(new float2(q.y, q.z)))));
            for (int k = 0; k < combien; k++) { float2 p = trouvees == 0 ? new float2(0, PREMIER) : new float2(places[k % trouvees].y, places[k % trouvees].z); fond = math.max(fond, p.y); float2 face = Ou(math.clamp(p.x, -demi, demi) - p.x, -p.y - MAILLE); poser(k, new float3(Ou(p.x, p.y), math.atan2(face.x, face.y))); }
            return front;
        }

        // De quel côté de l'ouverture se tient quelqu'un : `p`, à droite de la ligne et derrière elle. Vu de l'autre bord, on garde le même côté en avançant.
        const float RECULE = 8; static float Cote(float2 p) => math.atan2(p.x, p.y + RECULE);
        // Où en est quelqu'un qui veut y aller : de quel côté il s'y présente, puis à combien il en est, compté en négatif. `p` : depuis le milieu de la ligne.
        public static float2 Devant(float2 p, float2 vers) { var q = new float2(math.dot(p, Rangs.Droite(vers)), -math.dot(p, vers)); return new float2(Cote(new float2(q.x, math.max(0, q.y))), -math.length(q)); }
    }
}
