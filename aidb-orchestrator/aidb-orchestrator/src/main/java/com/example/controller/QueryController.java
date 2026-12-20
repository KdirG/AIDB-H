package com.example.controller;

import com.example.core.command.ConnectionCommand;
import com.example.core.command.SqlQueryCommand;
import com.example.database.entity.User;
import com.example.database.entity.DatabaseEntity;
import com.example.database.entity.SystemAiConfig;
import com.example.database.repository.UserRepository;
import com.example.database.repository.DatabaseRepository;
import com.example.database.repository.SystemAiConfigRepository;
import com.example.messaging.MessageProducer;
import com.example.service.QueryService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

@RestController
@RequestMapping("/api/v1")
@CrossOrigin(origins = {"http://localhost:3000", "http://localhost:3001", "tauri://localhost"})
public class QueryController {

    @Autowired
    private MessageProducer messageProducer;

    @Autowired
    private QueryService queryService;

    @Autowired
    private UserRepository userRepository;

    @Autowired
    private DatabaseRepository databaseRepository;

    @Autowired
    private SystemAiConfigRepository aiConfigRepository;

    @GetMapping("/databases/me")
    public ResponseEntity<?> getMyDatabases() {
        String username = SecurityContextHolder.getContext().getAuthentication().getName();
        User user = userRepository.findByUsername(username)
                .orElseThrow(() -> new RuntimeException("Kullanıcı bulunamadı."));
        return ResponseEntity.ok(user.getAllowedDatabases());
    }

    @PostMapping("/connect")
    public ResponseEntity<?> connect(@RequestBody ConnectionCommand command) {
        String username = SecurityContextHolder.getContext().getAuthentication().getName();
        String role = SecurityContextHolder.getContext().getAuthentication().getAuthorities().iterator().next().getAuthority();
        
        User user = userRepository.findByUsername(username)
                .orElseThrow(() -> new RuntimeException("Kullanıcı bulunamadı."));

        if (command.getDbId() != null) {
            DatabaseEntity selectedDb = databaseRepository.findById(command.getDbId())
                    .orElseThrow(() -> new RuntimeException("Seçilen veritabanı sistemde kayıtlı değil."));

            boolean hasAccess = role.contains("ADMIN") || user.getAllowedDatabases().stream()
                    .anyMatch(db -> db.getId().equals(selectedDb.getId()));

            if (!hasAccess) {
                return ResponseEntity.status(HttpStatus.FORBIDDEN)
                        .body(Map.of("error", "Bu veritabanına erişim yetkiniz bulunmamaktadır."));
            }
            
            command.setConnectionUrl(selectedDb.getConnectionUrl());
            command.setDbType(selectedDb.getDbType());
            command.setDatabaseName(selectedDb.getDbName());
        }

        command.setUserRole(role);
        command.setType("CONNECT");
        messageProducer.sendCommand(command);
        return ResponseEntity.ok(Map.of("requestId", command.getRequestId(), "status", "PENDING"));
    }

    @PostMapping("/drivers/status")
    public ResponseEntity<?> getDriverStatus() {
        ConnectionCommand command = new ConnectionCommand();
        command.setType("DRIVER_STATUS");
        messageProducer.sendCommand(command);
        return ResponseEntity.ok(Map.of("requestId", command.getRequestId(), "status", "PENDING"));
    }

    @PostMapping("/drivers/install")
    public ResponseEntity<?> installDriver(@RequestBody Map<String, String> payload) {
        String dbType = payload.getOrDefault("dbType", "");
        ConnectionCommand command = new ConnectionCommand();
        command.setType("INSTALL_DRIVER");
        command.setDbType(dbType);
        messageProducer.sendCommand(command);
        return ResponseEntity.ok(Map.of("requestId", command.getRequestId(), "status", "PENDING"));
    }

    @PostMapping("/query")
    public ResponseEntity<?> ask(@RequestBody SqlQueryCommand command) {
        // 1. Kullanıcı bilgilerini al
        String username = SecurityContextHolder.getContext().getAuthentication().getName();
        String role = SecurityContextHolder.getContext().getAuthentication().getAuthorities().iterator().next().getAuthority();
        
        // 2. Kullanıcıyı ve Seçtiği Veritabanını DB'den çek
        User user = userRepository.findByUsername(username)
                .orElseThrow(() -> new RuntimeException("Kullanıcı bulunamadı."));

        // AIDB-H: Departman bağlamı (hbys/lis/pharmacy/radiology/finance/cdw) veya klinik rol aktifse
        // daima çoklu-şemalı hastane PostgreSQL veritabanına (aidb_clinical) yönlendir.
        String reqTargetDb = command.getTargetDb() != null ? command.getTargetDb().trim().toLowerCase() : "auto";
        String reqHospitalRole = command.getHospitalRole() != null ? command.getHospitalRole().trim().toLowerCase() : "doctor";
        boolean isHospitalDeptTarget = java.util.Arrays.asList("hbys", "lis", "pharmacy", "radiology", "finance", "cdw").contains(reqTargetDb);
        boolean isClinicalRole = !"admin".equals(reqHospitalRole);
        String defaultHospitalUrl = System.getenv().getOrDefault(
                "AIDB_CLINICAL_SQLALCHEMY_URL",
                "postgresql+psycopg2://postgres:aidb1234@localhost:5433/aidb_clinical"
        );

        if (isHospitalDeptTarget || isClinicalRole) {
            command.setConnectionUrl(defaultHospitalUrl);
            command.setTargetDbType("postgresql");
            command.setDbId(null);
        } else if (command.getDbId() != null) {
            DatabaseEntity selectedDb = databaseRepository.findById(command.getDbId())
                    .orElseThrow(() -> new RuntimeException("Seçilen veritabanı sistemde kayıtlı değil."));

            // 3. ✨ YETKİ KONTROLÜ ✨
            boolean hasAccess = role.contains("ADMIN") || user.getAllowedDatabases().stream()
                    .anyMatch(db -> db.getId().equals(selectedDb.getId()));

            if (!hasAccess) {
                System.out.println("[SECURITY ALERT] Yetkisiz Erişim Denemesi! Kullanıcı: " + username + " DB: " + selectedDb.getDbName());
                return ResponseEntity.status(HttpStatus.FORBIDDEN)
                        .body(Map.of("error", "Bu veritabanına erişim yetkiniz bulunmamaktadır. Lütfen yöneticiye başvurun."));
            }

            // 4. Komutu Zenginleştir (Python Worker için gerekli bilgiler)
            command.setConnectionUrl(selectedDb.getConnectionUrl());
            command.setTargetDbType(selectedDb.getDbType());
        } else if (command.getConnectionUrl() == null || command.getConnectionUrl().trim().isEmpty()) {
            // AIDB-H varsayılan çoklu-şemalı hastane PostgreSQL veritabanı
            command.setConnectionUrl(defaultHospitalUrl);
            command.setTargetDbType("postgresql");
        }

        command.setUserRole(role);
        command.setAllowDdl(user.isCanModify());
        command.setType("QUERY");

        // Admin tarafından belirlenen aktif AI model yapılandırmasını sunucu tarafında zorunlu uygula
        SystemAiConfig activeAi = aiConfigRepository.findFirstByActiveTrue().orElseGet(SystemAiConfig::new);
        command.setLlmProvider(activeAi.getProvider());
        command.setLlmModel(activeAi.getModelName());
        command.setLlmBaseUrl(activeAi.getBaseUrl() != null ? activeAi.getBaseUrl() : "");
        command.setLlmApiKey(activeAi.getApiKey() != null ? activeAi.getApiKey() : "");

        System.out.println("[AIDB-H-LOG] Sorgu Yönlendiriliyor: " + command.getRawPrompt()
                + " | Rol: " + command.getHospitalRole()
                + " | Hedef DB: " + command.getTargetDb()
                + " | Model: " + activeAi.getProvider() + "/" + activeAi.getModelName());

        // 5. Mesajı Redis'e fırlat
        messageProducer.sendCommand(command);

        return ResponseEntity.ok(Map.of("requestId", command.getRequestId(), "status", "SENT"));
    }

    @PostMapping("/history")
    public ResponseEntity<?> getHistory(@RequestBody SqlQueryCommand command) {
        String username = SecurityContextHolder.getContext().getAuthentication().getName();
        String role = SecurityContextHolder.getContext().getAuthentication().getAuthorities().iterator().next().getAuthority();

        User user = userRepository.findByUsername(username)
                .orElseThrow(() -> new RuntimeException("Kullanıcı bulunamadı."));

        String defaultHospitalUrl = System.getenv().getOrDefault(
                "AIDB_CLINICAL_SQLALCHEMY_URL",
                "postgresql+psycopg2://postgres:aidb1234@localhost:5433/aidb_clinical"
        );

        if (command.getDbId() != null) {
            DatabaseEntity selectedDb = databaseRepository.findById(command.getDbId())
                    .orElseThrow(() -> new RuntimeException("Seçilen veritabanı sistemde kayıtlı değil."));

            boolean hasAccess = role.contains("ADMIN") || user.getAllowedDatabases().stream()
                    .anyMatch(db -> db.getId().equals(selectedDb.getId()));

            if (!hasAccess) {
                return ResponseEntity.status(HttpStatus.FORBIDDEN)
                        .body(Map.of("error", "Bu veritabanına erişim yetkiniz bulunmamaktadır."));
            }

            command.setConnectionUrl(selectedDb.getConnectionUrl());
            command.setTargetDbType(selectedDb.getDbType());
        } else if (command.getConnectionUrl() == null || command.getConnectionUrl().trim().isEmpty()) {
            command.setConnectionUrl(defaultHospitalUrl);
            command.setTargetDbType("postgresql");
        }

        command.setUserRole(role);
        command.setAllowDdl(false); // Sadece okuma (Salt-okunur denetim izi)
        command.setType("HISTORY_QUERY");

        System.out.println("[AIDB-H-LOG] Salt-Okunur Denetim İzi Sorgusu Yönlendiriliyor. Rol: " + command.getHospitalRole());

        messageProducer.sendCommand(command);

        return ResponseEntity.ok(Map.of("requestId", command.getRequestId(), "status", "SENT"));
    }

    // Klinik Kayit Degistirilemezlik Ilkesi: Dogrudan RESTORE / UPDATE kapali
    @PostMapping("/restore")
    public ResponseEntity<?> restoreTemporalData(@RequestBody Map<String, Object> payload) {
        return ResponseEntity.status(HttpStatus.FORBIDDEN).body(Map.of(
                "status", "BLOCKED",
                "error", "Klinik Kayıt Değiştirilemezlik Politikası: Sağlık kayıtları salt-eklemeli (append-only) ilkesine tabidir; eski sürüme geri yükleme (RESTORE) yapılamaz."
        ));
    }

    @PostMapping("/query/confirm")
    public ResponseEntity<?> confirmQuery(@RequestBody Map<String, String> request) {
        String requestId = request.get("requestId");
        String editedSql = request.get("editedSql");
        String username = SecurityContextHolder.getContext().getAuthentication().getName();
        String role = SecurityContextHolder.getContext().getAuthentication().getAuthorities().iterator().next().getAuthority();

        User user = userRepository.findByUsername(username)
                .orElseThrow(() -> new RuntimeException("Kullanıcı bulunamadı."));

        boolean success = queryService.confirmAndExecute(requestId, role, user.isCanModify(), editedSql);

        if (success) {
            return ResponseEntity.ok(Map.of("message", "İşlem onaylandı, yürütülüyor..."));
        } else {
            return ResponseEntity.status(HttpStatus.FORBIDDEN)
                    .body(Map.of("error", "Bu işlem için yetkiniz yok veya sorgu süresi doldu."));
        }
    }

    @PostMapping("/query/reject")
    public ResponseEntity<?> rejectQuery(@RequestBody Map<String, String> request) {
        String requestId = request.get("requestId");
        String username = SecurityContextHolder.getContext().getAuthentication().getName();
        String role = SecurityContextHolder.getContext().getAuthentication().getAuthorities().iterator().next().getAuthority();

        User user = userRepository.findByUsername(username)
                .orElseThrow(() -> new RuntimeException("Kullanıcı bulunamadı."));

        boolean success = queryService.rejectQuery(requestId, role, user.isCanModify());

        if (success) {
            return ResponseEntity.ok(Map.of("message", "İşlem başarıyla iptal edildi."));
        } else {
            return ResponseEntity.status(HttpStatus.FORBIDDEN)
                    .body(Map.of("error", "Bu işlem için yetkiniz yok veya işlem zaten iptal edilmiş."));
        }
    }

    @PostMapping("/query/cancel/{requestId}")
    public ResponseEntity<?> cancelRunningQuery(@PathVariable String requestId) {
        if (requestId == null || requestId.trim().isEmpty()) {
            return ResponseEntity.badRequest().body(Map.of("error", "Geçersiz requestId."));
        }
        String username = SecurityContextHolder.getContext().getAuthentication().getName();
        System.out.println("[AIDB-CANCEL] Kullanıcı sorguyu durdurdu: " + username + " | ID: " + requestId);

        queryService.cancelRunningQuery(requestId);
        SseController.completeAndRemove(requestId);

        return ResponseEntity.ok(Map.of("requestId", requestId, "status", "CANCELLED"));
    }
}