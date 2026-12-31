using LupuServ.Models;
using LupuServ.Services;
using Microsoft.Extensions.Logging.Abstractions;
using Npgsql;
using Xunit;

namespace LupuServ.Tests;

public sealed class PostgresEventStoreTests
{
    [PostgresFact]
    public async Task PersistsEventInUtcAndPreservesNullsAndText()
    {
        var connectionString = Environment.GetEnvironmentVariable("LUPUSERV_TEST_POSTGRES")!;
        await using var admin = NpgsqlDataSource.Create(connectionString);
        var schema = $"test_{Guid.NewGuid():N}";
        await using (var create = admin.CreateCommand($"CREATE SCHEMA {schema}"))
            await create.ExecuteNonQueryAsync();
        try
        {
            var builder = new NpgsqlConnectionStringBuilder(connectionString) { SearchPath = schema };
            await using var db = NpgsqlDataSource.Create(builder.ConnectionString);
            var store = new PostgresEventStore(db, NullLogger<PostgresEventStore>.Instance);
            await store.EnsureSchemaAsync();
            await store.EnsureSchemaAsync();
            var created = new DateTimeOffset(2026, 12, 31, 12, 30, 0, TimeSpan.FromHours(1));
            await store.StoreAsync(new EventRecord(created, "Alarm", "Sabotage Alarm", 1, null, "Tür", null, "line 1\nline 2"));

            await using var command = db.CreateCommand(
                "SELECT created_at, kind, event_type_name, event_type_value, zone_id, sensor_name, username, raw_message FROM events");
            await using var reader = await command.ExecuteReaderAsync();
            Assert.True(await reader.ReadAsync());
            Assert.Equal(created.UtcDateTime, reader.GetDateTime(0));
            Assert.Equal("Alarm", reader.GetString(1));
            Assert.Equal("Sabotage Alarm", reader.GetString(2));
            Assert.Equal(1, reader.GetInt32(3));
            Assert.True(reader.IsDBNull(4));
            Assert.Equal("Tür", reader.GetString(5));
            Assert.True(reader.IsDBNull(6));
            Assert.Equal("line 1\nline 2", reader.GetString(7));
            Assert.False(await reader.ReadAsync());
        }
        finally
        {
            await using var drop = admin.CreateCommand($"DROP SCHEMA {schema} CASCADE");
            await drop.ExecuteNonQueryAsync();
        }
    }

    private sealed class PostgresFactAttribute : FactAttribute
    {
        public PostgresFactAttribute()
        {
            if (string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("LUPUSERV_TEST_POSTGRES")))
                Skip = "Set LUPUSERV_TEST_POSTGRES to run against PostgreSQL.";
        }
    }
}
