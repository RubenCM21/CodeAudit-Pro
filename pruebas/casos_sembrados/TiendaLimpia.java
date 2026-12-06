import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import javax.sql.DataSource;

public class TiendaLimpia {
    private static final String CONSULTA = "SELECT codigo FROM pedidos WHERE cliente = ?";
    private final DataSource origen;

    public TiendaLimpia(DataSource origen) {
        this.origen = origen;
    }

    public List<String> buscar(String cliente) throws SQLException {
        List<String> codigos = new ArrayList<>();
        try (Connection conexion = origen.getConnection();
             PreparedStatement consulta = conexion.prepareStatement(CONSULTA)) {
            consulta.setString(1, cliente);
            try (ResultSet filas = consulta.executeQuery()) {
                while (filas.next()) {
                    codigos.add(filas.getString(1));
                }
            }
        }
        return codigos;
    }

    public boolean esAdmin(String rol) {
        return "admin".equals(rol);
    }

    public int sumar(int[] precios) {
        int total = 0;
        for (int i = 0; i < precios.length; i++) {
            total += precios[i];
        }
        return total;
    }

    public void limpiar(List<String> lista) {
        lista.removeIf(String::isEmpty);
    }

    public double promedio(int suma, int cantidad) {
        if (cantidad == 0) {
            throw new IllegalArgumentException("cantidad debe ser distinta de cero");
        }
        return (double) suma / cantidad;
    }
}
