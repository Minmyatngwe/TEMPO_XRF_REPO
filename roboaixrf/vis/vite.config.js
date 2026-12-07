const backend_url = "http://100.87.237.4:8080";

const geometry_api_key = process.env.GEOMETRY_VIEW_API_KEY;
const track_api_key = process.env.XRAY_TRACK_API_KEY;
const debug_api_key = process.env.DEBUG_FILE_API_KEY;

function remove_api_prefix(path) {
    return path.slice(4);
}
console.log("Geometry key loaded:", Boolean(geometry_api_key));
console.log("Track key loaded:", Boolean(track_api_key));
console.log("Debug key loaded:", Boolean(debug_api_key));
const config = {
    server: {
        allowedHosts:[
            "take-sporty-oil.ngrok-free.dev"
        ],
        proxy: {
            "/api/get_geometry_file": {
                target: backend_url,
                changeOrigin: true,
                rewrite: remove_api_prefix,
                headers: {
                    "X-API-KEY": geometry_api_key
                }
            },

            "/api/get_xrf_track_file": {
                target: backend_url,
                changeOrigin: true,
                rewrite: remove_api_prefix,
                headers: {
                    "X-API-KEY": track_api_key
                }
            },

            "/api/get_debug_file": {
                target: backend_url,
                changeOrigin: true,
                rewrite: remove_api_prefix,
                headers: {
                    "X-API-KEY": debug_api_key
                }
            }
        }
    }
};

export default config;