// MapNuke's classes that draw, reduced by us to what its layout code and its map writer ask of them.
using System.Collections;
using System.Collections.Generic;
using UnityEngine;

public class ArtConfiguration
{
    public float ProvinceSizeX = 2.56f, ProvinceSizeY = 1.6f;       // of MapNuke's "Default Map Art"
}

public class ArtManager
{
    public static ArtManager s_art_manager = new ArtManager();
    public ArtConfiguration CurrentArtConfiguration = new ArtConfiguration();
    public RenderTexture Texture;
    public IEnumerator GenerateElements(List<ProvinceMarker> lands, List<ConnectionMarker> borders, NodeLayoutData layout, float width, float height)
    {
        yield break;
    }
}

public class ProvinceMarker : MonoBehaviour
{
    public Node Node { get; private set; }
    public bool IsDummy { get; private set; }       // a second picture of a land at the far edge
    public int ProvinceNumber => Node.ID;
    public void SetNode(Node node) => Node = node;
    public void SetDummy(bool dummy, ProvinceMarker of) => IsDummy = dummy;
    public void AddLinkedProvince(ProvinceMarker twin) => Node = twin.Node;
    public void AddConnection(ConnectionMarker border) { }
    public void SetWidget(ProvinceWidget widget) { }
    public void OffsetWidget() { }
    public void UpdateArtStyle() { }
    public void ShowLabel(bool on) { }
    public void LockProvinceData(bool locked) => Node.LockProvinceData(locked);
}

public class ConnectionMarker : MonoBehaviour
{
    public Connection Connection { get; private set; }
    public void SetConnection(Connection connection) => Connection = connection;
    public void SetEdgeConnection(bool edge) { }
    public void SetProvinces(ProvinceMarker one, ProvinceMarker other) { }
    public void SetEndPoints(Vector3 one, Vector3 other) { }
    public void SetWidget(ConnectionWidget widget) { }
    public void UpdateArtStyle() { }
    public void RecalculatePoly() { }
    public void LockConnectionData(bool locked) => Connection.LockConnectionData(locked);
}

public class ProvinceWidget : MonoBehaviour { public void SetParent(ProvinceMarker land) { } }
public class ConnectionWidget : MonoBehaviour { public void SetParent(ConnectionMarker border) { } }
public class MapBorder { public void SetBorders(Vector3 low, Vector3 high) { } }
