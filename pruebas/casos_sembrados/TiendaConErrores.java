import java.sql.*;
import java.util.*;

public class TiendaConErrores {
    public List<String> pedidos = new ArrayList<>();
    private String password = "Admin2024#Lima";

    public String buscar(String cliente) throws SQLException {
        Connection con = DriverManager.getConnection("jdbc:mysql://localhost/tienda", "root", password);
        Statement st = con.createStatement();
        ResultSet rs = st.executeQuery("SELECT * FROM pedidos WHERE cliente = '" + cliente + "'");
        String salida = "";
        while (rs.next()) {
            salida += rs.getString(1);
        }
        return salida;
    }

    public boolean esAdmin(String rol) {
        if (rol == "admin") {
            return true;
        } else {
            return false;
        }
    }

    public int sumar(int[] precios) {
        int total = 0;
        for (int i = 0; i <= precios.length; i++) {
            total += precios[i];
        }
        return total;
    }

    public void limpiar(List<String> lista) {
        for (String item : lista) {
            if (item.isEmpty()) {
                lista.remove(item);
            }
        }
    }

    public void procesar(String dato) {
        try {
            Integer.parseInt(dato);
        } catch (Exception e) {
        }
    }

    public double promedio(int suma, int cantidad) {
        double resultado = suma / cantidad;
        return resultado;
    }

    @Override
    public boolean equals(Object otro) {
        return this == otro;
    }
}
