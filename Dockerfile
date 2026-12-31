FROM --platform=$BUILDPLATFORM mcr.microsoft.com/dotnet/sdk:10.0-noble AS build

WORKDIR /src
COPY global.json nuget.config ./
COPY ["src/LupuServ.csproj", "src/"]
RUN dotnet restore "src/LupuServ.csproj"
COPY src/ src/
ARG MINVERVERSIONOVERRIDE=0.0.0-local
RUN dotnet publish src/LupuServ.csproj -c Release --no-restore --no-self-contained \
    -o /app/publish -p:UseAppHost=false -p:MinVerVersionOverride="$MINVERVERSIONOVERRIDE"

FROM mcr.microsoft.com/dotnet/runtime:10.0-alpine AS final
WORKDIR /app
COPY --from=build /app/publish .
USER $APP_UID
ENTRYPOINT ["dotnet", "LupuServ.dll"]
