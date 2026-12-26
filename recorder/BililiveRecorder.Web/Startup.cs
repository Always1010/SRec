// LiveStudy 2026-12-26. Adapted from BililiveRecorder v2.20.0 (GPLv3).
// Only the local control API is needed. Keep the browser UI in LiveStudy.
using System.Linq;
using System.Net;
using BililiveRecorder.Core;
using BililiveRecorder.Web.Graphql;
using BililiveRecorder.Web.Models;
using GraphQL;
using GraphQL.Server;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.Server.Kestrel.Core;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.FileProviders;

namespace BililiveRecorder.Web
{
    public class Startup
    {
        public void ConfigureServices(IServiceCollection services)
        {
            // GraphQL.Server's Newtonsoft request reader uses synchronous reads.
            services.Configure<KestrelServerOptions>(options => options.AllowSynchronousIO = true);
            services.AddSingleton(new CompositeFileProvider(new ManifestEmbeddedFileProvider(typeof(Startup).Assembly)));
            services.AddRouting();
            GraphQL.MicrosoftDI.GraphQLBuilderExtensions.AddGraphQL(services)
                .AddServer(true)
                .AddNewtonsoftJson()
                .AddSchema<RecorderSchema>()
                .AddDefaultEndpointSelectorPolicy()
                .AddGraphTypes(typeof(RecorderSchema).Assembly);
        }

        public void Configure(IApplicationBuilder app, IRecorder recorder)
        {
            app.Use(async (context, next) =>
            {
                var ip = context.Connection.RemoteIpAddress;
                if (ip == null || !IPAddress.IsLoopback(ip) ||
                    context.Request.Host.Host is not ("localhost" or "127.0.0.1" or "[::1]") ||
                    context.Request.Headers.ContainsKey("Origin"))
                {
                    context.Response.StatusCode = 403;
                    return;
                }
                await next();
            });
            app.UseMiddleware<OpenAccessWarningMiddleware>();
            app.UseMiddleware<BasicAuthMiddleware>();
            app.UseRouting();
            app.UseEndpoints(endpoints =>
            {
                endpoints.MapGraphQL<RecorderSchema>();
                endpoints.MapGet("/api/version", ctx => ctx.Response.WriteAsJsonAsync(RecorderVersion.Instance));
                endpoints.MapGet("/api/room", ctx => ctx.Response.WriteAsJsonAsync(
                    recorder.Rooms.Select(r => new {
                        r.RoomConfig.RoomId, r.RoomConfig.AutoRecord, r.ShortId, r.Name, r.Title,
                        r.Streaming, r.Recording, r.DanmakuConnected, r.LastCheckedAt
                    }).ToArray()));
                endpoints.MapGet("/", ctx => ctx.Response.WriteAsync(
                    "LiveStudy / BililiveRecorder " + GitVersionInformation.FullSemVer +
                    " - GPLv3. Manage rooms in LiveStudy on port 8787."));
            });
        }
    }
}
