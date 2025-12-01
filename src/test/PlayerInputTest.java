// PlayerInputTest.java
package test;

import gameobject.PlayerInput;
import util.InputValidator;

public class PlayerInputTest {
    public static void main(String[] args) {
        // 정상 입력
        PlayerInput normal = new PlayerInput();
        normal.moveUp = true;
        normal.directionX = 0.707;
        normal.directionY = 0.707;
        System.out.println("Normal: " + normal);
        System.out.println("Valid: " + InputValidator.validateInput(normal));
        
        // 비정규화된 입력
        PlayerInput unnormalized = new PlayerInput();
        unnormalized.directionX = 5.0;
        unnormalized.directionY = 3.0;
        System.out.println("\nUnnormalized: " + unnormalized);
        System.out.println("Valid: " + InputValidator.validateInput(unnormalized));
        
        PlayerInput sanitized = InputValidator.sanitizeInput(unnormalized);
        System.out.println("Sanitized: " + sanitized);
        System.out.println("Valid: " + InputValidator.validateInput(sanitized));
        
        // NaN 입력
        PlayerInput nan = new PlayerInput();
        nan.directionX = Double.NaN;
        nan.directionY = Double.POSITIVE_INFINITY;
        System.out.println("\nNaN: " + nan);
        System.out.println("Valid: " + InputValidator.validateInput(nan));
        
        PlayerInput sanitizedNan = InputValidator.sanitizeInput(nan);
        System.out.println("Sanitized: " + sanitizedNan);
    }
}