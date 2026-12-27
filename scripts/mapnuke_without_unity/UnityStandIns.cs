// The few parts of Unity that MapNuke's layout code calls, written by us. Nothing is drawn.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;

// MapNuke reads its folders in whatever order the system lists them. Sorted, a seed gives the same map everywhere.
public static class Directory
{
    public static string[] GetFiles(string folder) => System.IO.Directory.GetFiles(folder).OrderBy(f => f, StringComparer.Ordinal).ToArray();
    public static bool Exists(string folder) => System.IO.Directory.Exists(folder);
    public static void CreateDirectory(string folder) => System.IO.Directory.CreateDirectory(folder);
}

namespace UnityEngine
{
    public struct Vector2
    {
        public float x, y;
        public Vector2(float x, float y) { this.x = x; this.y = y; }
        public static Vector2 operator +(Vector2 a, Vector2 b) => new Vector2(a.x + b.x, a.y + b.y);
        public static Vector2 operator /(Vector2 a, float n) => new Vector2(a.x / n, a.y / n);
        public static float Distance(Vector2 a, Vector2 b) => MathF.Sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y));
    }

    public struct Vector3
    {
        public float x, y, z;
        public Vector3(float x, float y, float z = 0) { this.x = x; this.y = y; this.z = z; }
        public static Vector3 zero => new Vector3(0, 0, 0);
        public Vector3 normalized { get { var far = Distance(this, zero); return far > 1e-5f ? this / far : zero; } }
        public static Vector3 operator +(Vector3 a, Vector3 b) => new Vector3(a.x + b.x, a.y + b.y, a.z + b.z);
        public static Vector3 operator -(Vector3 a, Vector3 b) => new Vector3(a.x - b.x, a.y - b.y, a.z - b.z);
        public static Vector3 operator *(Vector3 a, float n) => new Vector3(a.x * n, a.y * n, a.z * n);
        public static Vector3 operator /(Vector3 a, float n) => new Vector3(a.x / n, a.y / n, a.z / n);
        public static float Distance(Vector3 a, Vector3 b)
        {
            var d = a - b;
            return MathF.Sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        }
    }

    public struct Color { public float r, g, b, a; }

    public static class Mathf
    {
        public static int RoundToInt(float n) => (int)MathF.Round(n);       // halves to the even number, as in Unity
        public static float Abs(float n) => MathF.Abs(n);
        public static float Min(float a, float b) => MathF.Min(a, b);
        public static float Max(float a, float b) => MathF.Max(a, b);
        public static int Max(int a, int b) => Math.Max(a, b);
        public static int Clamp(int n, int low, int high) => Math.Clamp(n, low, high);
    }

    // Marsaglia's xorshift128, the kind of generator Unity uses. The same number need not give the same map as in the real program.
    public static class Random
    {
        static uint a, b, c, d;

        public static void InitState(int seed)
        {
            a = (uint)seed;
            b = a * 1812433253u + 1;
            c = b * 1812433253u + 1;
            d = c * 1812433253u + 1;
        }

        static uint Next()
        {
            var t = a ^ (a << 11);
            (a, b, c) = (b, c, d);
            return d = d ^ (d >> 19) ^ t ^ (t >> 8);
        }

        // whole numbers never reach the upper end, broken ones may
        public static int Range(int low, int high) => high <= low ? low : low + (int)(Next() % (uint)(high - low));
        public static float Range(float low, float high) => low + (high - low) * ((Next() & 0x7FFFFF) / (float)0x7FFFFF);
    }

    public static class Debug
    {
        public static void LogWarning(object text) => Console.Error.WriteLine(text);
        public static void LogError(object text) => Console.Error.WriteLine(text);
    }

    public static class Application { public static string dataPath; }
    public static class Time { public static float realtimeSinceStartup => 0; }     // no time passes, so MapNuke never pauses to draw

    public class Transform { public Vector3 position; }

    public class GameObject
    {
        readonly Dictionary<Type, MonoBehaviour> parts = new Dictionary<Type, MonoBehaviour>();
        public readonly Transform transform = new Transform();
        public static GameObject Instantiate(GameObject pattern) => new GameObject();
        public static void Destroy(GameObject thing) { }

        public T GetComponent<T>() where T : MonoBehaviour, new()
        {
            if (!parts.TryGetValue(typeof(T), out var part)) parts[typeof(T)] = part = new T { gameObject = this };
            return (T)part;
        }
    }

    public class MonoBehaviour
    {
        public GameObject gameObject = new GameObject();
        public Transform transform => gameObject.transform;

        public object StartCoroutine(IEnumerator steps)
        {
            while (steps.MoveNext()) if (steps.Current is IEnumerator inner) StartCoroutine(inner);
            return null;
        }
    }

    // named by the part of MapNuke's writer that saves pictures, which we do not call
    public class RenderTexture { public int width, height; }
    public enum TextureFormat { RGB24 }
    public struct Rect { public Rect(float x, float y, float width, float height) { } }
    public class Texture2D
    {
        public Texture2D(int width, int height, TextureFormat format, bool mipmaps) { }
        public void ReadPixels(Rect from, int x, int y) => throw new NotSupportedException();
        public byte[] EncodeToTGA() => throw new NotSupportedException();
        public byte[] EncodeToPNG() => throw new NotSupportedException();
    }
}
