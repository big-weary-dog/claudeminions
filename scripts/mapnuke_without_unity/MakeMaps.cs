// Runs MapNuke's own steps in their order and writes the maps. Arguments: MapNuke's Assets folder, the folder for the maps, a layout file,
// the nations (numbers or MapNuke's names, "|" between them), "wet" or "dry" (no lakes, above or below), then a name and a seed for each map.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Xml.Serialization;
using UnityEngine;

// The rest of this class is cut out of MapNuke's GenerationManager.cs when we build: reading its files and naming the lands.
public partial class GenerationManager
{
    public static GenerationManager s_generation_manager = new GenerationManager();
    public bool HasFogOfWar => false;                                                           // switched off in MapNuke's window
    public Color OverlayColor => new Color { r = 1f, g = 1f, b = 0.1176f, a = 0.149f };        // of "Default Map Art"
    private CustomNameDataCollection m_name_data;
    private CustomNameFormatCollection m_name_formats;

    public static void Main(string[] args)
    {
        Application.dataPath = args[0];
        AllNationData.Init();
        s_generation_manager.load_nation_data();
        s_generation_manager.load_name_data();
        NodeLayoutData layout;
        using (var file = File.OpenRead(args[2])) layout = ((NodeLayoutCollection)new XmlSerializer(typeof(NodeLayoutCollection)).Deserialize(file)).Layouts[0];
        var nations = args[3].Split('|').Select(Nation).ToList();
        Application.dataPath = args[1];
        for (var i = 5; i < args.Length; i += 2) s_generation_manager.Make(args[i], int.Parse(args[i + 1]), layout, nations, args[4] == "dry");
    }

    // The Middle Age one if a number is shared, and of two variants the plain one, which has the shorter name.
    static PlayerData Nation(string wanted) => new PlayerData(
        AllNationData.AllNations.Where(n => n.Name == wanted || n.ID != -1 && n.ID.ToString() == wanted).OrderBy(n => n.Name.Length).ThenBy(n => n.Name, StringComparer.Ordinal)
            .FirstOrDefault() ?? throw new ArgumentException("MapNuke does not know the nation " + wanted));

    void Make(string name, int seed, NodeLayoutData layout, List<PlayerData> nations, bool dry)
    {
        UnityEngine.Random.InitState(seed);
        GeneratorSettings.Initialize();                                             // MapNuke's own frequencies
        if (dry)
            foreach (var lakes in new[] { GeneratorSettings.s_generator_settings.LakeFreq, GeneratorSettings.s_generator_settings.CaveLakeFreq }) lakes.Update(0f, 0f);
        WorldGenerator.GenerateWorld(false, true, false, true, nations, layout);    // its switches as they stand when it starts
        var manager = new ElementManager { MapBorder = new MapBorder() };
        manager.StartCoroutine(manager.GenerateElements(WorldGenerator.GetNodes(), WorldGenerator.GetConnections(), layout));
        set_province_names(manager.Provinces);

        var lands = manager.Provinces.Where(p => !p.IsDummy).OrderBy(p => p.ProvinceNumber).ToList();
        int width = Mathf.RoundToInt(layout.X * manager.X * 100), height = Mathf.RoundToInt(layout.Y * manager.Y * 100);
        var spots = lands.Select(p => ((int)((p.transform.position.x + manager.X) * 100), (int)((p.transform.position.y + manager.Y) * 100))).ToArray();
        var ground = Ground(spots, width, height);
        Vector2 low = new Vector2(-manager.X, -manager.Y), high = new Vector2(manager.X * (layout.X - 1), manager.Y * (layout.Y - 1));

        MapFileWriter.GenerateText(name, layout, manager, nations, low, high, manager.Provinces, false, ground, true);
        var folder = Folder(name);
        var above = lands.Select(p => Tint(p.Node.ProvinceData.Terrain)).ToArray();
        Picture(folder + name + ".tga", ground, spots, above, width, height);
        Picture(folder + name + "_winter.tga", ground, spots, above.Select(c => c.Select(v => (byte)((v + 230) / 2)).ToArray()).ToArray(), width, height);
        if (lands.All(p => p.Node.ProvinceData.IsCaveWall)) return;
        MapFileWriter.GenerateCaveLayerText(name, name + "_plane2", layout, manager, nations, low, high, manager.Provinces, false, ground);
        var below = lands.Select(p => p.Node.ProvinceData.IsCaveWall ? new byte[] { 25, 25, 30 } : Tint(p.Node.ProvinceData.CaveTerrain).Select(v => (byte)(v / 2)).ToArray());
        Picture(folder + name + "_plane2.tga", ground, spots, below.ToArray(), width, height);
    }

    static string Folder(string name) => Application.dataPath + "/Export/" + name + "/";

    // Which land owns each point, from the bottom left: the one whose middle is nearest, also around the edges.
    static int[] Ground((int x, int y)[] spots, int width, int height)
    {
        var owner = new int[width * height];
        Parallel.For(0, height, y =>
        {
            var near = new List<(int land, int up)>();
            for (var i = 0; i < spots.Length; i++)
            {
                var up = Math.Abs(spots[i].y - y);
                up = Math.Min(up, height - up);
                if (up <= 320) near.Add((i, up * up));                              // two rows of lands: nobody further can be nearest
            }
            for (var x = 0; x < width; x++)
            {
                var best = int.MaxValue;
                foreach (var (land, up) in near)
                {
                    var side = Math.Abs(spots[land].x - x);
                    side = Math.Min(side, width - side);
                    var far = side * side + up;
                    if (far < best) (best, owner[y * width + x]) = (far, land + 1);
                }
            }
        });
        return owner;
    }

    static byte[] Tint(Terrain t) =>
        t.IsFlagSet(Terrain.SEA) ? new byte[] { 60, 100, 160 } : t.IsFlagSet(Terrain.SWAMP) ? new byte[] { 90, 110, 80 } :
        t.IsFlagSet(Terrain.WASTE) ? new byte[] { 190, 160, 110 } : t.IsFlagSet(Terrain.FOREST) ? new byte[] { 50, 100, 50 } :
        t.IsFlagSet(Terrain.HIGHLAND) || t.IsFlagSet(Terrain.MOUNTAINS) ? new byte[] { 130, 115, 100 } :
        t.IsFlagSet(Terrain.FARM) ? new byte[] { 200, 190, 90 } : new byte[] { 130, 170, 90 };

    // Each land in one colour with a dark edge, and the one white point in its middle by which the game finds it.
    static void Picture(string path, int[] ground, (int x, int y)[] spots, byte[][] tints, int width, int height)
    {
        var bytes = new byte[18 + width * height * 3];
        (bytes[2], bytes[12], bytes[13], bytes[14], bytes[15], bytes[16]) = (2, (byte)width, (byte)(width >> 8), (byte)height, (byte)(height >> 8), 24);
        for (int i = 0, at = 18; i < ground.Length; i++, at += 3)
        {
            var edge = i + 1 < ground.Length && ground[i] != ground[i + 1] || i + width < ground.Length && ground[i] != ground[i + width];
            var tint = tints[ground[i] - 1];
            for (var k = 0; k < 3; k++) bytes[at + k] = edge ? (byte)20 : tint[2 - k];
        }
        foreach (var (x, y) in spots) bytes.AsSpan(18 + (y * width + x) * 3, 3).Fill(255);
        File.WriteAllBytes(path, bytes);
    }
}
