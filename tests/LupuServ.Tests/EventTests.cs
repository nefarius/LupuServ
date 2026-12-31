using LupuServ.Models;
using LupuServ.Services.Web;
using Xunit;

namespace LupuServ.Tests;

public sealed class EventTests
{
    [Theory]
    [InlineData("Zone:5 PIR EG, Sabotage Alarm", 1, 5)]
    [InlineData("Zone:5 PIR EG, Sabotage Alarm deaktiviert", 2, 5)]
    [InlineData("Zone:5 PIR EG, Innenbereich Alarm", 3, 5)]
    [InlineData("Innenbereich Alarm gemeldet von Sensor PIR EG", 4, null)]
    [InlineData("Sabotage Alarm gemeldet von Sensor PIR EG", 5, null)]
    [InlineData("Sabotage Alarm deaktiviert gemeldet von Sensor PIR EG", 6, null)]
    public void AlarmParsesAndMaps(string message, int value, int? zone)
    {
        Assert.True(AlarmEvent.TryParse(message, out var parsed));
        var row = Assert.IsType<AlarmEvent>(parsed).ToRecord(message);
        Assert.Equal("Alarm", row.Kind);
        Assert.Equal(AlarmEventType.FromValue(value).Name, row.EventTypeName);
        Assert.Equal(value, row.EventTypeValue);
        Assert.Equal(zone, row.ZoneId);
        Assert.Equal("PIR EG", row.SensorName);
        Assert.Equal(message, row.RawMessage);
    }

    [Theory]
    [InlineData("Panel, Arm", 1)]
    [InlineData("Panel, Home", 2)]
    [InlineData("Panel, Disarm", 3)]
    public void PerimeterParsesAndMaps(string message, int value)
    {
        Assert.True(PerimeterStatusEvent.TryParse(message, out var parsed));
        var row = Assert.IsType<PerimeterStatusEvent>(parsed).ToRecord(message);
        Assert.Equal("PerimeterStatus", row.Kind);
        Assert.Equal(value, row.EventTypeValue);
        Assert.Equal("Panel", row.Username);
        Assert.Null(row.ZoneId);
    }

    [Fact]
    public void SensorAndMobilityParseAndMap()
    {
        const string sensor = "Zone:0 Panel, Periodischer Test Report";
        const string mobility = "Zone:3 Door, DC Open - Mobility";
        Assert.True(SensorStatusEvent.TryParse(sensor, out var status));
        Assert.True(ZoneMobilityEvent.TryParse(mobility, out var movement));
        var statusRow = Assert.IsType<SensorStatusEvent>(status).ToRecord(sensor);
        var movementRow = Assert.IsType<ZoneMobilityEvent>(movement).ToRecord(mobility);
        Assert.Equal(("SensorStatus", 0, "Panel", 1), (statusRow.Kind, statusRow.ZoneId!.Value, statusRow.SensorName, statusRow.EventTypeValue));
        Assert.Equal(("ZoneMobility", 3, "Door", 1), (movementRow.Kind, movementRow.ZoneId!.Value, movementRow.SensorName, movementRow.EventTypeValue));
    }

    [Theory]
    [InlineData("\n")]
    [InlineData("\r\n")]
    public async Task SerializerReadsCentralStationEnvelope(string newline)
    {
        using var content = new StringContent($"/*-secure-{newline}{{\"key\":42}}{newline}*/");
        var result = await new BrokenJsonSerializer().FromHttpContentAsync<Dictionary<string, int>>(content);
        Assert.NotNull(result);
        Assert.Equal(42, result["key"]);
    }
}
